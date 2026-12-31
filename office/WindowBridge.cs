// One UI Automation observation or one state-bound gesture. Global input requires an explicit physical request.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Windows.Automation;
using System.Web.Script.Serialization;

partial class WindowBridge {
    [DllImport("user32.dll")] static extern IntPtr GetLastActivePopup(IntPtr hwnd);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hwnd,out int pid);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr hwnd);
    [DllImport("user32.dll")] static extern bool IsWindowEnabled(IntPtr hwnd);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr hwnd);
    delegate bool EnumProc(IntPtr h,IntPtr l);
    [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb,IntPtr l);
    [DllImport("user32.dll")] static extern IntPtr GetWindow(IntPtr h,uint mode);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h,StringBuilder name,int max);
    [DllImport("user32.dll")] static extern IntPtr SendMessageTimeout(IntPtr h,uint msg,IntPtr w,IntPtr l,uint flags,uint timeout,out IntPtr result);
    [DllImport("user32.dll")] static extern bool IsChild(IntPtr parent,IntPtr child);
    static bool NativeButton(AutomationElement target,IntPtr root,int pid) {
        var h=new IntPtr(target.Current.NativeWindowHandle);
        var name=new StringBuilder(180);
        if(h==IntPtr.Zero || GetClassName(h,name,180)==0)return false;
        string cls=name.ToString();
        if(!String.Equals(cls,"Button",StringComparison.OrdinalIgnoreCase) &&
            !cls.StartsWith("WindowsForms10.BUTTON.",StringComparison.OrdinalIgnoreCase))return false;
        if(!IsChild(root,h)||!Eligible(h,pid)||!IsWindowEnabled(h))throw new Exception();
        IntPtr result;
        if(SendMessageTimeout(h,0x00F5,IntPtr.Zero,IntPtr.Zero,0x22,1500,out result)==IntPtr.Zero)throw new Exception();
        return true;
    }
    static bool Eligible(IntPtr h,int pid){
        int id;
        var name=new StringBuilder(180);
        return IsWindowVisible(h)&&!IsIconic(h)&&GetWindowThreadProcessId(h,out id)!=0&&id==pid&&
            GetClassName(h,name,180)>0&&!name.ToString().Contains("InputIndicatorOverlay")&&name.ToString()!="UAC Input Indicator"&&name.ToString()!="ComboLBox"&&name.ToString()!="tooltips_class32";
    }
    static JavaScriptSerializer json=new JavaScriptSerializer();
    public class Request {
        public string document {get;set;} public string cell {get;set;} public string[][] rows {get;set;} public int pid {get;set;} public string path {get;set;} public string action {get;set;} public string token {get;set;} public string text {get;set;} public int index {get;set;} public int x {get;set;} public int y {get;set;} public int x2 {get;set;} public int y2 {get;set;} public bool detail {get;set;} public bool physical {get;set;} public uint? last {get;set;} public bool foreground {get;set;}
    }
    public class Row {
        public string role,label,id,identity,state,value; public bool enabled;
        public List<string> ops=new List<string>();
    }
    static string Short(string s) {
        return (s??"").Length<=150?s:s.Substring(0,150);
    }
    static IntPtr Window(Process p,Request req) {
        if(p.HasExited || !String.Equals(p.MainModule.FileName,req.path,StringComparison.OrdinalIgnoreCase))throw new Exception();
        p.Refresh();
        if(req.foreground){
            var current=GetForegroundWindow();
            if(current==IntPtr.Zero||!Eligible(current,req.pid)||!IsWindowEnabled(current))throw new Exception();
            return current;
        }
        var windows=new List<IntPtr>();
        EnumWindows(delegate(IntPtr handle,IntPtr l){
            if(Eligible(handle,req.pid)&&GetWindow(handle,4)==IntPtr.Zero)windows.Add(handle);
            return true;
        },IntPtr.Zero);
        if(windows.Count!=1)throw new Exception();
        IntPtr h=windows[0];
        IntPtr modal=GetLastActivePopup(h);
        if(modal!=IntPtr.Zero && modal!=h && Eligible(modal,req.pid))h=modal;
        if(!IsWindowEnabled(h))throw new Exception();
        return h;
    }
    static string Fingerprint(object o) {
        using(var hash=SHA256.Create())return Convert.ToBase64String(hash.ComputeHash(Encoding.UTF8.GetBytes(json.Serialize(o))));
    }
    static Row Read(AutomationElement e,int pid){
        var c=e.Current;
        if(c.ProcessId!=pid || c.IsOffscreen || c.IsPassword)return null;
        var r=new Row {role=c.ControlType.ProgrammaticName.Substring(12),label=Short(c.Name),id=Short(c.AutomationId),
            identity=String.Join(".",e.GetRuntimeId()),enabled=c.IsEnabled};
        object pat;
        if(r.role=="Edit" && e.TryGetCurrentPattern(ValuePattern.Pattern,out pat)){
            var v=((ValuePattern)pat).Current;
            using(var sha=SHA256.Create())r.state=Convert.ToBase64String(sha.ComputeHash(Encoding.UTF8.GetBytes(v.Value)));
            if(!v.IsReadOnly)r.ops.Add("set");
        }
        if(r.role=="CheckBox" || r.role=="Button"){
            if(e.TryGetCurrentPattern(TogglePattern.Pattern,out pat)){
                r.value=((TogglePattern)pat).Current.ToggleState.ToString();
                r.ops.Add("toggle");
            }
        }
        if(r.role=="Button" || r.role=="MenuItem" || r.role=="SplitButton"){
            if(e.TryGetCurrentPattern(InvokePattern.Pattern,out pat))r.ops.Add("click");
        }
        if(r.role=="RadioButton" || r.role=="ListItem" || r.role=="TabItem" || r.role=="TreeItem"){
            if(e.TryGetCurrentPattern(SelectionItemPattern.Pattern,out pat)){
                r.value=((SelectionItemPattern)pat).Current.IsSelected?"Selected":"";
                r.ops.Add("select");
            }
        }
        if(r.role=="ComboBox"||r.role=="MenuItem"||r.role=="TreeItem"){
            if(e.TryGetCurrentPattern(ExpandCollapsePattern.Pattern,out pat)){
                r.value=((ExpandCollapsePattern)pat).Current.ExpandCollapseState.ToString();
                if(r.value=="Collapsed")r.ops.Add("expand");
            }
        }
        if(!r.enabled)r.ops.Clear();
        return r;
    }
    static int Main(){
        try{
            SetProcessDPIAware();
            var req=json.Deserialize<Request>(new StreamReader(Console.OpenStandardInput(),Encoding.UTF8).ReadToEnd());
            if(req.physical && ((!req.foreground&&req.action!="activate"&&req.action!="paperFocus")||SetThreadDpiAwarenessContext(new IntPtr(-4))==IntPtr.Zero))return 4;
            if(req.action=="overview")return Overview(req);
            var p=Process.GetProcessById(req.pid);
            IntPtr h=Window(p,req);
            if(req.action=="fileDialog")return FileDialog(h,req);
            if(req.action=="paperState"||req.action=="paperEdit"||req.action=="paperFocus")return PaperAction(p,h,req);
            var root=AutomationElement.FromHandle(h);
            if(root.Current.ProcessId!=req.pid || root.Current.IsPassword)throw new Exception();
            var title=Short(root.Current.Name);
            if(req.action=="activate")return Activate(p,h,req,root,title);
            if(req.physical||req.action=="frame"||req.action=="tap"||req.action=="chars"||req.action=="key"||req.action=="drag"||req.action=="wheel")return Pixels(p,h,req,root,title);
            var rows=new List<Row>();
            var nodes=new List<AutomationElement>();
            var pending=new Queue<AutomationElement>();
            pending.Enqueue(root);
            var walker=TreeWalker.ControlViewWalker;
            int visits=0;
            while(pending.Count>0 && visits<500 && rows.Count<130){
                var parent=pending.Dequeue();
                for(var e=walker.GetFirstChild(parent);e!=null && ++visits<=500 && rows.Count<130;e=walker.GetNextSibling(e)){
                    if(e.Current.ProcessId!=req.pid || e.Current.IsPassword)continue;
                    var r=Read(e,req.pid);
                    if(r!=null && (r.ops.Count>0 || r.label.Length>0) && r.role!="TitleBar"){
                        rows.Add(r);nodes.Add(e);
                    }
                    if(e.Current.ControlType!=ControlType.TitleBar && e.Current.ControlType!=ControlType.Edit)pending.Enqueue(e);
                }
            }
            string token=Fingerprint(new object[]{req.pid,h.ToInt64(),title,rows});
            if(req.action=="read"){
                var buf=Encoding.UTF8.GetBytes(json.Serialize(new{title=title,token=token,rows=rows,draft=(p.ProcessName=="DraftPad"||p.ProcessName=="SumPad")?Short(root.Current.HelpText):""}));
                Console.OpenStandardOutput().Write(buf,0,buf.Length);
                return 0;
            }
            if(req.token!=token || h!=Window(p,req))return 3;
            var target=nodes[req.index];
            var check=Read(target,req.pid);
            if(check==null || !check.ops.Contains(req.action) || Fingerprint(check)!=Fingerprint(rows[req.index]))return 3;
            // Standard Win32 buttons can otherwise ask UIA to simulate foreground keyboard focus.
            if((req.action=="click" || req.action=="toggle") && NativeButton(target,h,req.pid))return 0;
            switch(req.action){
                case "click":((InvokePattern)target.GetCurrentPattern(InvokePattern.Pattern)).Invoke();break;
                case "toggle":((TogglePattern)target.GetCurrentPattern(TogglePattern.Pattern)).Toggle();break;
                case "select":((SelectionItemPattern)target.GetCurrentPattern(SelectionItemPattern.Pattern)).Select();break;
                case "expand":((ExpandCollapsePattern)target.GetCurrentPattern(ExpandCollapsePattern.Pattern)).Expand();break;
                case "set":
                    if(String.IsNullOrEmpty(req.text)||req.text.Length>350)return 4;
                    ((ValuePattern)target.GetCurrentPattern(ValuePattern.Pattern)).SetValue(req.text);break;
                default:return 4;
            }
            return 0;
        }catch(Exception e){Console.Error.Write(e.GetType().Name+(e is InvalidOperationException || e is Microsoft.CSharp.RuntimeBinder.RuntimeBinderException?" "+e.Message:""));return 2;}
    }
}
