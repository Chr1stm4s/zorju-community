using System;
using System.IO;
using System.Reflection;
using System.Diagnostics;
using System.Threading;
using System.Text;
using System.Drawing;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
using Microsoft.Win32;
#if NET
using System.Text.Json;
#else
using System.Web.Script.Serialization;
#endif

// One native office, two original entry points. No listener on a TCP port.
internal sealed class OfficeHost : Form {
    const string Home="https://office.zorju.invalid/";
    readonly WebView2 view=new WebView2();
    readonly string directory=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Zorju","Office");
    readonly string smoke;
    readonly string runtime;
    readonly object sync=new object();
#if NET
    Process? worker;
    StreamWriter? channel;
#else
    Process worker;
    StreamWriter channel;
#endif
    volatile bool closing;
    int code=0;
    int speaking;
    readonly Label status=new Label{Dock=DockStyle.Fill,Text="Zorju  ·  กำลังเปิดออฟฟิศ…",ForeColor=Color.Cornsilk,TextAlign=ContentAlignment.MiddleCenter,Font=new Font("Segoe UI",15)};
    static string Field(string json,string key){
#if NET
        using(var doc=JsonDocument.Parse(json)){
            JsonElement element;
            return doc.RootElement.TryGetProperty(key,out element)?(element.GetString()??string.Empty):string.Empty;
        }
#else
        var d=new JavaScriptSerializer().Deserialize<System.Collections.Generic.Dictionary<string,object>>(json);
        object value;return d.TryGetValue(key,out value)?(value as string??string.Empty):string.Empty;
#endif
    }
    public static int Run(string[] args) {
        string shot=args.Length==2&&args[0]=="--office-smoke"?Path.GetFullPath(args[1]):string.Empty;
        string scope=@"Local\Zorju.VoiceOffice"+(shot.Length==0?"":".Test");
        bool first;
        using(var gate=new Mutex(true,scope,out first))
        using(var show=new EventWaitHandle(false,EventResetMode.AutoReset,scope+".Show")){
            if(!first){ show.Set();return 0; }
            Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
            using(var form=new OfficeHost(shot)){
                var handle=form.Handle;
                var registration=ThreadPool.RegisterWaitForSingleObject(show,(_,timed)=>form.UI(delegate{
                    if(form.WindowState==FormWindowState.Minimized)form.WindowState=FormWindowState.Normal;
                    form.Show();form.Activate();
                }),null,Timeout.Infinite,false);
                Application.Run(form);
                registration.Unregister(null);return form.code;
            }
        }
    }
    void UI(Action a){
        try{if(!closing&&IsHandleCreated)BeginInvoke((System.Windows.Forms.MethodInvoker)delegate{if(!closing)a();});}
        catch(InvalidOperationException){}
    }
    OfficeHost(string shot){
        runtime=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"OfficeRuntime.exe");
        smoke=shot;
        if(smoke.Length>0){code=3;directory=Path.Combine(Path.GetDirectoryName(shot)??AppDomain.CurrentDomain.BaseDirectory,"qa-profile");}
        Directory.CreateDirectory(directory);
        Text="Zorju  ·  ออฟฟิศ"; Width=1340;Height=870;MinimumSize=new Size(720,560);
        StartPosition=FormStartPosition.CenterScreen;
        Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        BackColor=Color.FromArgb(22,54,55);
        view.Dock=DockStyle.Fill;view.DefaultBackgroundColor=BackColor;
        Controls.Add(view);Controls.Add(status);status.BringToFront();
#if NET
        FormBorderStyle=FormBorderStyle.None;
        Padding=new Padding(5);
        Controls.Add(new OfficeFrame(this));
        MaximizedBounds=Screen.FromControl(this).WorkingArea;
        LocationChanged+=(_,_)=>{if(WindowState==FormWindowState.Normal)MaximizedBounds=Screen.FromControl(this).WorkingArea;};
#endif
        SystemEvents.SessionSwitch+=LockChanged;
        var guard=new System.Windows.Forms.Timer{Interval=45000};
        guard.Tick+=delegate{guard.Stop();if(smoke.Length>0)Close();};
        if(smoke.Length>0)guard.Start();
        FormClosing+=delegate{
            closing=true;SystemEvents.SessionSwitch-=LockChanged;
            guard.Stop();guard.Dispose();
            if(worker!=null){
                try{Write("{\"op\":\"quit\"}");worker.StandardInput.Close();
                    if(!worker.WaitForExit(3200)) {
#if NET
                        worker.Kill(true);
#else
                        worker.Kill();
#endif
                    }
                }catch(Exception ex){Log(ex.Message);}
                worker.Dispose();
            }
        };
        Shown+=async delegate{
            try{
                var env=await CoreWebView2Environment.CreateAsync(null,Path.Combine(directory,"WebView"));
                await view.EnsureCoreWebView2Async(env);
                var c=view.CoreWebView2;
                c.Settings.AreDevToolsEnabled=false;c.Settings.AreHostObjectsAllowed=false;
                c.Settings.AreDefaultContextMenusEnabled=false;c.Settings.IsStatusBarEnabled=false;
                c.NavigationStarting+=(_,e)=>e.Cancel=e.Uri!=Home;
                c.NewWindowRequested+=(_,e)=>e.Handled=true;
                c.PermissionRequested+=(_,e)=>e.State=CoreWebView2PermissionState.Deny;
                c.AddWebResourceRequestedFilter("*",CoreWebView2WebResourceContext.All);
                c.WebResourceRequested+=(_,e)=>{
                    var u=e.Request.Uri;
                    if(u.StartsWith("data:")||u.StartsWith("blob:"))return;
                    string name=u==Home?"index.html":u.StartsWith(Home,StringComparison.Ordinal)?u.Substring(Home.Length):"";
                    var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("office."+name);
                    if(stream==null){e.Response=env.CreateWebResourceResponse(null,404,"Missing","");return;}
                    var mime=name.EndsWith(".js")?"text/javascript":name.EndsWith(".css")?"text/css":name.EndsWith(".woff2")?"font/woff2":"text/html";
                    e.Response=env.CreateWebResourceResponse(stream,200,"OK","Content-Type: "+mime+"\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff");
                };
                c.WebMessageReceived+=(_,e)=>{
                    if(e.Source!=Home||closing)return;
                    try{
                        string input=e.TryGetWebMessageAsString();
                        if(input==null||input.Length>262144||input.Contains("\n")||input.Contains("\r"))return;
                        string op=Field(input,"op");
                        if(input.Length>32768&&op!="motionResult")return;
                        if(op=="speech"){Speak(Field(input,"text"));return;}
                        if(op=="title"){Text=Field(input,"title")+"  ·  Powered by Zorju";return;}
                        if(op=="hello"){if(worker==null)Launch();status.Visible=false;}
                        Write(input);
                    }catch(Exception ex){Fail(ex.Message);}
                };
                c.Navigate(Home);
            }catch(Exception ex){Fail(ex.Message);}
        };
    }
    void Log(string message){
        try{File.AppendAllText(Path.Combine(directory,"diagnostics.txt"),DateTime.Now.ToString("s")+" "+message+"\r\n");}catch{}
    }
#if NET
    protected override void WndProc(ref Message m){
        base.WndProc(ref m);
        if(m.Msg!=0x84||WindowState!=FormWindowState.Normal)return;
        var p=PointToClient(new Point(unchecked((int)m.LParam.ToInt64())));
        int edge=p.X<Padding.Left?1:p.X>=Width-Padding.Right?2:0;
        if(p.Y<Padding.Top)m.Result=12+edge;
        else if(p.Y>=Height-Padding.Bottom)m.Result=15+edge;
        else if(edge!=0)m.Result=9+edge;
    }
#endif
    void Fail(string message){Log(message);status.Text="เปิดออฟฟิศไม่สำเร็จ · "+message;status.Visible=true;status.BringToFront();}
    void Write(string message){
        lock(sync){if(channel!=null&&worker!=null&&!worker.HasExited)channel.WriteLine(message);}
    }
    void LockChanged(object s,SessionSwitchEventArgs e){
        bool unlocked=e.Reason==SessionSwitchReason.SessionUnlock||e.Reason==SessionSwitchReason.SessionLogon;
        try{Write(unlocked?"{\"op\":\"lock\",\"active\":false}":"{\"op\":\"lock\",\"active\":true}");}catch{}
    }
    static object SpeechObject(string id) {
        var type=Type.GetTypeFromProgID(id);
        if(type==null)throw new InvalidOperationException("Windows voice unavailable");
        var result=Activator.CreateInstance(type);
        if(result==null)throw new InvalidOperationException("Windows voice unavailable");
        return result;
    }
    void Speak(string message){
        if(smoke.Length>0||string.IsNullOrWhiteSpace(message)||Interlocked.Exchange(ref speaking,1)!=0)return;
        Write("{\"op\":\"talking\",\"active\":true}");
        var th=new Thread(delegate(){
            try{
                dynamic voice=SpeechObject("SAPI.SpVoice");
                dynamic token=SpeechObject("SAPI.SpObjectToken");
                token.SetId(@"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices\Tokens\MSTTS_V110_thTH_Pattara");
                voice.Voice=token;
                voice.Speak(message,16);
            }catch(Exception ex){Log("TTS: "+ex.Message);}
            finally{try{if(!closing)Write("{\"op\":\"talking\",\"active\":false}");}catch{}Interlocked.Exchange(ref speaking,0);}
        });
        th.IsBackground=true;th.SetApartmentState(ApartmentState.STA);th.Start();
    }
    bool captured;
    void Launch(){
        var info=new ProcessStartInfo(runtime){UseShellExecute=false,CreateNoWindow=true,
            RedirectStandardInput=true,RedirectStandardOutput=true,RedirectStandardError=true,
            StandardOutputEncoding=new UTF8Encoding(false),StandardErrorEncoding=new UTF8Encoding(false),
            WorkingDirectory=Path.GetDirectoryName(runtime)};
        info.EnvironmentVariables["PYTHONUTF8"]="1";
        if(smoke.Length>0)info.EnvironmentVariables["LOCALAPPDATA"]=directory;
        worker=new Process{StartInfo=info,EnableRaisingEvents=true};
        worker.Exited+=delegate{UI(()=>Fail("OfficeRuntime stopped"));};
        worker.ErrorDataReceived+=(_,e)=>{if(e.Data!=null)Log(e.Data);};
        worker.OutputDataReceived+=(_,e)=>{
            if(string.IsNullOrWhiteSpace(e.Data)||e.Data[0]!='{')return;
            UI(async delegate{
                try{
                    var c=view.CoreWebView2;
                    if(c==null||c.Source!=Home)return;
                    c.PostWebMessageAsJson(e.Data);
                    if(smoke.Length>0&&!captured&&e.Data.Contains("\"event\":\"state\"")){
                        captured=true;
                        await System.Threading.Tasks.Task.Delay(5700);
                        var check=await c.ExecuteScriptAsync("document.body.classList.contains('ready') && (!!document.querySelector('.label') || !!document.querySelector('#welcome[open]'))");
                        using(var file=File.Create(smoke))await c.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,file);
                        code=check=="true"?0:5;Close();
                    }
                }catch(Exception ex){Fail(ex.Message);}
            });
        };
        worker.Start();channel=new StreamWriter(worker.StandardInput.BaseStream,new UTF8Encoding(false)){AutoFlush=true};
        worker.BeginErrorReadLine();worker.BeginOutputReadLine();
    }
}
