// Explicit full-display requests only. One foreground-bound SendInput batch per observation.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Automation;

partial class WindowBridge {
    [DllImport("user32.dll")] static extern int GetSystemMetrics(int i);
    [DllImport("user32.dll")] static extern IntPtr SetThreadDpiAwarenessContext(IntPtr value);
    [DllImport("user32.dll")] static extern IntPtr WindowFromPoint(Point pt);
    [DllImport("user32.dll")] static extern bool ClientToScreen(IntPtr h,ref Point pt);
    [DllImport("user32.dll")] static extern bool GetLastInputInfo(ref Stamp stamp);
    [DllImport("user32.dll")] static extern short GetAsyncKeyState(int code);
    [DllImport("user32.dll")] static extern uint SendInput(uint count,Input[] data,int size);
    [StructLayout(LayoutKind.Sequential)] struct Stamp {public uint size,time;}
    [StructLayout(LayoutKind.Sequential)] struct Mouse {public int x,y,data;public uint flags,time;public UIntPtr info;}
    [StructLayout(LayoutKind.Sequential)] struct Key {public ushort key,scan;public uint flags,time;public UIntPtr info;}
    [StructLayout(LayoutKind.Explicit)] struct Payload {
        [FieldOffset(0)] public Mouse mouse;
        [FieldOffset(0)] public Key key;
    }
    [StructLayout(LayoutKind.Sequential)] struct Input {public uint kind; public Payload value;}
    static uint Last(){
        Stamp s=new Stamp{size=8};
        if(!GetLastInputInfo(ref s))throw new Exception();
        return s.time;
    }
    [DllImport("user32.dll")] static extern IntPtr OpenInputDesktop(uint flags,bool inherit,uint access);
    [DllImport("user32.dll")] static extern bool CloseDesktop(IntPtr desktop);
    [DllImport("user32.dll")] static extern IntPtr GetThreadDesktop(uint tid);
    [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern bool GetUserObjectInformation(IntPtr h,int n,StringBuilder buf,int len,out int needed);
    static string DesktopName(IntPtr h){
        var buf=new StringBuilder(256);
        int need;
        if(!GetUserObjectInformation(h,2,buf,512,out need))throw new Exception();
        return buf.ToString();
    }
    static bool Idle(IntPtr h,uint last){
        var input=OpenInputDesktop(0,false,1);
        if(input==IntPtr.Zero)return false;
        try{if(DesktopName(input)!=DesktopName(GetThreadDesktop(GetCurrentThreadId())))return false;}
        finally{CloseDesktop(input);}
        foreach(int k in new int[]{1,2,4,5,6,16,17,18,27,91,92})if(GetAsyncKeyState(k)<0)return false;
        return h==GetForegroundWindow() && Last()==last;
    }
    static Input Pointer(uint flags,int data=0){
        return new Input{value=new Payload{mouse=new Mouse{flags=flags,data=data}}};
    }
    static Input Move(Point pt,Rectangle screen){
        var v=Pointer(0xc001); // absolute + virtual desktop + move
        v.value.mouse.x=(int)((pt.X-screen.Left+0.5)*65536/screen.Width);
        v.value.mouse.y=(int)((pt.Y-screen.Top+0.5)*65536/screen.Height);
        return v;
    }
    static void Press(List<Input> events,ushort code,ushort ch,uint flags){
        var k=new Input{kind=1,value=new Payload{key=new Key{key=code,scan=ch,flags=flags}}};
        events.Add(k);
        k.value.key.flags|=2;
        events.Add(k);
    }
    static int Respond(object result){
        json.MaxJsonLength=18000000;
        var bytes=Encoding.UTF8.GetBytes(json.Serialize(result));
        Console.OpenStandardOutput().Write(bytes,0,bytes.Length);
        return 0;
    }
    // Focus fallback for a visible title bar. Never click client pixels, close buttons,
    // obscured windows or another process to change the foreground.
    static int Activate(Process p,IntPtr h,Request r,AutomationElement root,string title){
        IntPtr before=GetForegroundWindow();
        if(!r.physical||r.foreground||!r.last.HasValue||before.ToInt64().ToString()!=r.token||
           !Idle(before,r.last.Value)||Private(root)||String.IsNullOrEmpty(title)||
           Regex.IsMatch(title,@"(?i)password|log.?in|sign.?in|checkout|credentials|administrator|รหัสผ่าน|ชำระเงิน|เข้าสู่ระบบ"))return 3;
        var screen=new Rectangle(GetSystemMetrics(76),GetSystemMetrics(77),GetSystemMetrics(78),GetSystemMetrics(79));
        var origin=new Point();Rectangle size;
        if(!GetClientRect(h,out size)||size.Width<130||!ClientToScreen(h,ref origin))return 4;
        foreach(int offset in new int[]{size.Width/2,size.Width/3,70}){
            var pt=new Point(origin.X+offset,origin.Y-14);
            if(!screen.Contains(pt)||WindowFromPoint(pt)!=h)continue;
            IntPtr hit;
            if(SendMessageTimeout(h,0x84,IntPtr.Zero,new IntPtr(Coords(pt)),0x22,400,out hit)==IntPtr.Zero||hit.ToInt64()!=2)continue;
            var events=new Input[]{Move(pt,screen),Pointer(2),Pointer(4)};
            if(Window(p,r)!=h||!Idle(before,r.last.Value)||WindowFromPoint(pt)!=h)return 3;
            if(SendInput(3,events,Marshal.SizeOf(typeof(Input)))!=3)return 4;
            return Respond(new{last=Last()});
        }
        return 4;
    }
    static int Overview(Request r){
        uint last=Last();
        IntPtr h=GetForegroundWindow();
        if(!r.physical || !Idle(h,last) || (r.last.HasValue && last!=r.last.Value))return 3;
        if(h!=IntPtr.Zero){
            var root=AutomationElement.FromHandle(h);
            if(Private(root)||Regex.IsMatch(root.Current.Name,@"(?i)password|log.?in|sign.?in|checkout|credentials|administrator|รหัสผ่าน|ชำระเงิน|เข้าสู่ระบบ"))return 4;
        }
        int w=GetSystemMetrics(78),height=GetSystemMetrics(79);
        if(w<100||height<100||w>16384||height>8192||(long)w*height>40000000)return 4;
        double scale=Math.Min(1,Math.Min(1600.0/w,1100.0/height));
        using(var bmp=new Bitmap(w,height,PixelFormat.Format24bppRgb)){
            using(var g=Graphics.FromImage(bmp))g.CopyFromScreen(GetSystemMetrics(76),GetSystemMetrics(77),0,0,bmp.Size);
            using(var small=new Bitmap(bmp,(int)Math.Round(w*scale),(int)Math.Round(height*scale)))
            using(var buf=new MemoryStream()){
                small.Save(buf,ImageFormat.Png);
                if(!Idle(h,last))return 3;
                return Respond(new{image=Convert.ToBase64String(buf.ToArray()),w=small.Width,height=small.Height,last=last});
            }
        }
    }
    // The model sees the application at readable resolution on multi-monitor desktops.
    // The crop and the desktop must come from the very same capture.
    static string Detail(Bitmap screen,Rectangle rect){
        double scale=Math.Min(1,Math.Min(1440.0/rect.Width,1000.0/rect.Height));
        using(var source=screen.Clone(rect,screen.PixelFormat))
        using(var image=new Bitmap(source,(int)Math.Round(rect.Width*scale),(int)Math.Round(rect.Height*scale)))
        using(var buf=new MemoryStream()){
            image.Save(buf,ImageFormat.Png);
            return Convert.ToBase64String(buf.ToArray());
        }
    }
    static bool SafeElement(AutomationElement e,int pid){
        if(e==null||e.Current.ProcessId!=pid||e.Current.IsPassword||!e.Current.IsEnabled)return false;
        string label=e.Current.Name+" "+e.Current.AutomationId;
        return e.Current.ControlType!=ControlType.Hyperlink &&
            !Regex.IsMatch(label,@"(?i)password|log.?in|sign.?in|purchase|submit|delete|remove|publish|send\b|checkout|confirm|payment|download|upload|install|allow|approve|accept|agree|save\b|apply\b|run\b|script|terminal|shell|admin|recent files|https?:|[a-z]:\\|\.(exe|lnk|bat|cmd|docx?|xlsx?|pptx?|pdf)\b|รหัสผ่าน|ชำระ|จ่าย|ซื้อ|ลบ|ส่ง|เผยแพร่|ติดตั้ง|ยืนยัน|ตกลง|บันทึก");
    }
    static int Physical(Process p,IntPtr h,Request r,AutomationElement root,string title){
        uint last=Last();
        if(!r.foreground || !Idle(h,last) || (r.last.HasValue && last!=r.last.Value))return 3;
        var screen=new Rectangle(GetSystemMetrics(76),GetSystemMetrics(77),GetSystemMetrics(78),GetSystemMetrics(79));
        Rectangle client; var origin=new Point();
        if(screen.Width<32||screen.Height<32||screen.Width>16384||screen.Height>8192||
           (long)screen.Width*screen.Height>40000000||!GetClientRect(h,out client)||!ClientToScreen(h,ref origin))return 4;
        client.Location=origin;
        var visible=Rectangle.Intersect(client,screen);
        if(visible.Width<32||visible.Height<32)return 4;
        string token;
        using(var bmp=new Bitmap(screen.Width,screen.Height,PixelFormat.Format24bppRgb)){
            using(var g=Graphics.FromImage(bmp))g.CopyFromScreen(screen.Location,Point.Empty,screen.Size,CopyPixelOperation.SourceCopy);
            var rect=visible;rect.Offset(-screen.Left,-screen.Top);
            using(var area=bmp.Clone(rect,bmp.PixelFormat))
            using(var hash=SHA256.Create())
            using(var buf=new MemoryStream()){
                area.Save(buf,ImageFormat.Bmp);
                token=Fingerprint(new object[]{r.pid,h.ToInt64(),title,screen.ToString(),client.ToString(),
                    Convert.ToBase64String(hash.ComputeHash(buf.GetBuffer(),0,(int)buf.Length))});
            }
            if(r.action=="frame"){
                double scale=Math.Min(1,Math.Min(1600.0/screen.Width,1100.0/screen.Height));
                using(var small=new Bitmap(bmp,(int)Math.Round(screen.Width*scale),(int)Math.Round(screen.Height*scale)))
                using(var buf=new MemoryStream()){
                    small.Save(buf,ImageFormat.Png);
                    string detail=r.detail?Detail(bmp,rect):null;
                    if(!Idle(h,last)||Window(p,r)!=h)return 3;
                    return Respond(new{token=token,image=Convert.ToBase64String(buf.ToArray()),w=small.Width,height=small.Height,
                        rawW=screen.Width,rawH=screen.Height,last=last,detail=detail,
                        client=new int[]{rect.X,rect.Y,rect.Width,rect.Height},
                        target=new int[]{rect.Left*1000/screen.Width,rect.Top*1000/screen.Height,rect.Right*1000/screen.Width,rect.Bottom*1000/screen.Height}});
                }
            }
        }
        if(!r.last.HasValue||token!=r.token||!Idle(h,last)||Private(root))return 3;
        var events=new List<Input>();
        int pid;
        var gui=new Gui{size=Marshal.SizeOf(typeof(Gui))};
        if(!GetGUIThreadInfo(GetWindowThreadProcessId(h,out pid),ref gui)||pid!=r.pid||gui.active!=h||
           gui.capture!=IntPtr.Zero||gui.menu!=IntPtr.Zero||gui.move!=IntPtr.Zero)return 3;
        if(r.action=="saveAs"){
            if(!r.detail || !r.last.HasValue || gui.focus==IntPtr.Zero || !Allowed(gui.focus,h,pid))return 4;
            if(r.index==123)Press(events,123,0,0);
            else if(r.index==83){
                foreach(ushort key in new ushort[]{17,16})events.Add(new Input{kind=1,value=new Payload{key=new Key{key=key}}});
                Press(events,83,0,0);
                foreach(ushort key in new ushort[]{16,17})events.Add(new Input{kind=1,value=new Payload{key=new Key{key=key,flags=2}}});
            }else return 4;
        }else if(r.action=="chars" || r.action=="key"){
            if(gui.focus==IntPtr.Zero || !Allowed(gui.focus,h,pid))return 4;
            var focused=AutomationElement.FocusedElement;
            if(focused==null||focused.Current.ProcessId!=pid||focused.Current.IsPassword)return 4;
            if(r.detail&&!SafeElement(focused,pid))return 4;
            if(r.action=="chars"){
                if(String.IsNullOrEmpty(r.text)||r.text.Length>250||Regex.IsMatch(r.text,@"[\x00-\x1f\x7f]"))return 4;
                foreach(char ch in r.text)Press(events,0,ch,4);
            }else{
                int k=r.index;
                if(k!=9 && k!=27 && (k<33||k>40))return 4;
                Press(events,(ushort)k,0,k>=33?1u:0u);
            }
        }else{
            var a=new Point(screen.X+r.x,screen.Y+r.y);
            var b=new Point(screen.X+r.x2,screen.Y+r.y2);
            if(!visible.Contains(a))return 4;
            var child=WindowFromPoint(a);
            if(child==IntPtr.Zero||!Allowed(child,h,pid))return 4;
            if(r.detail&&!SafeElement(AutomationElement.FromPoint(new System.Windows.Point(a.X,a.Y)),pid))return 4;
            events.Add(Move(a,screen));
            if(r.action=="wheel"){
                if(r.index!=120 && r.index!=-120)return 4;
                events.Add(Pointer(0x800,r.index));
            }else{
                if(r.action!="tap"&&r.action!="drag")return 4;
                events.Add(Pointer(2));
                if(r.action=="drag"){
                    if(!visible.Contains(b))return 4;
                    for(int i=1;i<=20;i++){
                        var pt=new Point(a.X+(b.X-a.X)*i/20,a.Y+(b.Y-a.Y)*i/20);
                        if(WindowFromPoint(pt)!=child)return 4;
                        events.Add(Move(pt,screen));
                    }
                }
                events.Add(Pointer(4));
            }
            if(WindowFromPoint(a)!=child)return 3;
        }
        if(Window(p,r)!=h||!Idle(h,last))return 3;
        uint sent=SendInput((uint)events.Count,events.ToArray(),Marshal.SizeOf(typeof(Input)));
        if(sent!=events.Count)return 4;
        return Respond(new{last=Last()});
    }
}
