// Window-only capture and input. Never moves the desktop pointer or sends global keystrokes.
using System;
using System.IO;
using System.Text;
using System.Drawing;
using System.Drawing.Imaging;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Windows.Automation;
using System.Security.Cryptography;
using System.Text.RegularExpressions;
partial class WindowBridge {
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] static extern bool GetClientRect(IntPtr h, out Rectangle bounds);
    [DllImport("user32.dll")] static extern bool PrintWindow(IntPtr h,IntPtr dc,uint flags);
    [DllImport("user32.dll")] static extern IntPtr ChildWindowFromPointEx(IntPtr h,Point p,uint flags);
    [DllImport("user32.dll")] static extern int MapWindowPoints(IntPtr a,IntPtr b,ref Point p,int n);
    [DllImport("user32.dll")] static extern bool GetGUIThreadInfo(uint tid,ref Gui info);
    [StructLayout(LayoutKind.Sequential)] struct Gui {
        public int size, flags;
        public IntPtr active,focus,capture,menu,move,caret;
        public Rectangle rect;
    }
    static string Frame(IntPtr h, Request req, string title, out Rectangle size, out byte[] png) {
        if(!GetClientRect(h,out size)||size.Width<32||size.Height<32||size.Width>7680||size.Height>4320)throw new Exception();
        using(var bmp=new Bitmap(size.Width,size.Height,PixelFormat.Format24bppRgb)){
            using(var g=Graphics.FromImage(bmp)){
                var dc=g.GetHdc();
                try{ if(!PrintWindow(h,dc,3))throw new Exception(); }
                finally{g.ReleaseHdc(dc);}
            }
            using(var buf=new MemoryStream()){
                bmp.Save(buf,ImageFormat.Png);
                png=buf.ToArray();
            }
        }
        if(png.Length>12000000)throw new Exception();
        using(var hash=SHA256.Create())return Fingerprint(new object[]{req.pid,h.ToInt64(),title,Convert.ToBase64String(hash.ComputeHash(png))});
    }
    static bool Private(AutomationElement root) {
        if(root.Current.IsPassword)return true;
        var condition=new PropertyCondition(AutomationElement.IsPasswordProperty,true);
        return root.FindFirst(TreeScope.Descendants,condition)!=null;
    }
    static void Send(IntPtr h,uint msg,int w,int l,int pid) {
        IntPtr result;
        if(!Eligible(h,pid)||!IsWindowEnabled(h)||SendMessageTimeout(h,msg,new IntPtr(w),new IntPtr(l),0x22,900,out result)==IntPtr.Zero)throw new Exception();
    }
    static IntPtr Hit(IntPtr root,ref Point p,int pid) {
        var h=root;
        for(int i=0;i<18;i++){
            var c=ChildWindowFromPointEx(h,p,7);
            if(c==h||c==IntPtr.Zero)break;
            if(!IsChild(root,c)||!Eligible(c,pid))throw new Exception();
            MapWindowPoints(h,c,ref p,1);h=c;
        }
        return h;
    }
    static int Coords(Point p){return (p.X&65535)|((p.Y&65535)<<16);}
    static bool Allowed(IntPtr h,IntPtr root,int pid){
        if(h!=root&&!IsChild(root,h))return false;
        if(!Eligible(h,pid)||!IsWindowEnabled(h))return false;
        var node=AutomationElement.FromHandle(h).Current;
        return !node.IsPassword && node.ProcessId==pid && !Regex.IsMatch(node.Name+" "+node.AutomationId,
            @"(?i)password|login|purchase|submit|delete|remove|publish|send|checkout|confirm|payment|download|upload|install|allow|approve|accept|agree|save|apply|run\b|script|terminal|shell|admin|รหัสผ่าน|ชำระ|จ่าย|ซื้อ|ลบ|ส่ง|เผยแพร่|ติดตั้ง|ยืนยัน|ตกลง|บันทึก");
    }
    static int Pixels(Process p,IntPtr h,Request req,AutomationElement root,string title){
        if(req.foreground && h!=GetForegroundWindow())return 3;
        if(Private(root)||Regex.IsMatch(title,@"(?i)password|log.?in|sign.?in|checkout|credentials|administrator|รหัสผ่าน|ชำระเงิน|เข้าสู่ระบบ"))return 4;
        if(req.physical)return Physical(p,h,req,root,title);
        Rectangle size;byte[] png;
        var token=Frame(h,req,title,out size,out png);
        if(Window(p,req)!=h || req.foreground && h!=GetForegroundWindow())return 3;
        if(req.action=="frame"){
            json.MaxJsonLength=18000000;
            var b=Encoding.UTF8.GetBytes(json.Serialize(new{token=token,image=Convert.ToBase64String(png),w=size.Width,height=size.Height}));
            Console.OpenStandardOutput().Write(b,0,b.Length);
            return 0;
        }
        if(req.token!=token||Private(root))return 3;
        int pid=req.pid;
        if(req.action=="chars" || req.action=="key"){
            var info=new Gui();info.size=Marshal.SizeOf(typeof(Gui));
            int target;
            if(!GetGUIThreadInfo(GetWindowThreadProcessId(h,out target),ref info))return 4;
            var f=info.focus;
            if(f==IntPtr.Zero && GetWindow(h,5)==IntPtr.Zero)f=h;
            if(f==IntPtr.Zero||!Allowed(f,h,pid))return 4;
            if(req.action=="chars"){
                if(String.IsNullOrEmpty(req.text)||req.text.Length>250||Regex.IsMatch(req.text,@"[\x00-\x1f\x7f]"))return 4;
                foreach(char ch in req.text){
                    if(req.foreground&&GetForegroundWindow()!=h)return 3;
                    Send(f,0x102,(int)ch,1,pid);
                }
            }else{
                int k=req.index;
                if(k!=9 && k!=27 && (k<33||k>40))return 4;
                Send(f,0x100,k,1,pid);Send(f,0x101,k,unchecked((int)0xc0000001),pid);
            }
            return 0;
        }
        var a=new Point(req.x,req.y);var end=new Point(req.x2,req.y2);
        if(!size.Contains(a))return 4;
        var child=Hit(h,ref a,pid);
        if(!Allowed(child,h,pid))return 4;
        if(req.action=="wheel"){
            if(req.index!=120 && req.index!=-120)return 4;
            MapWindowPoints(child,IntPtr.Zero,ref a,1);
            Send(child,0x20a,req.index<<16,Coords(a),pid);return 0;
        }
        if(req.action!="tap" && req.action!="drag")return 4;
        if(req.action=="drag"&&(!size.Contains(end)||Hit(h,ref end,pid)!=child))return 4;
        if(req.foreground && h!=GetForegroundWindow())return 3;
        Send(child,0x200,0,Coords(a),pid);
        Send(child,0x201,1,Coords(a),pid);
        var last=a;
        try{
            if(req.action=="drag")for(int i=1;i<=10;i++){
                last=new Point(a.X+(end.X-a.X)*i/10,a.Y+(end.Y-a.Y)*i/10);
                Send(child,0x200,1,Coords(last),pid);
            }
        }finally{Send(child,0x202,0,Coords(last),pid);}
        return 0;
    }
}
