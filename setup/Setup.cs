using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Windows.Forms;
[assembly:AssemblyProduct("Zorju Community")]
[assembly:AssemblyVersion("8.27.0.0")]
internal sealed class Setup:Form {
    internal const string VersionText="8.27.0";
    [DllImport("user32.dll")]static extern bool ReleaseCapture();
    [DllImport("user32.dll")]static extern IntPtr SendMessage(IntPtr h,int m,int w,int l);
    [DllImport("user32.dll")]static extern bool SetProcessDPIAware();
    [STAThread]static void Main(string[] args){
        SetProcessDPIAware();
        Application.EnableVisualStyles();
#if REMOVE
        // Execute the small uninstaller outside the directory that will be removed.
        if(String.Equals(Application.ExecutablePath,Path.Combine(Install.Home,"app","Remove.exe"),StringComparison.OrdinalIgnoreCase)){
            string temp=Path.Combine(Path.GetTempPath(),"Zorju-Remove-"+Guid.NewGuid().ToString("N")+".exe");
            File.Copy(Application.ExecutablePath,temp);
            Process.Start(new ProcessStartInfo(temp){WorkingDirectory=Path.GetTempPath()});
            return;
        }
        Application.Run(new Setup(true));
#else
        Application.Run(new Setup(false));
#endif
    }
    readonly bool remove,upgrade;
    readonly Image room=Image.FromStream(Assembly.GetExecutingAssembly().GetManifestResourceStream("office"));
    readonly Color cream=Color.FromArgb(255,248,231),ink=Color.FromArgb(31,69,62),
        leaf=Color.FromArgb(32,98,76),gold=Color.FromArgb(255,206,123),sage=Color.FromArgb(181,218,189);
    readonly Rectangle action=new Rectangle(569,390,288,56),close=new Rectangle(859,6,46,38);
    int progress;
    bool busy,done,over,xover;
    string status="",error="";
    float factor;
    public Setup(bool uninstall){
        remove=uninstall;
        upgrade=File.Exists(Install.Target(Install.Home));
        FormBorderStyle=FormBorderStyle.None;
        StartPosition=FormStartPosition.CenterScreen;
        Text=remove?"ถอนการติดตั้ง Zorju Community":"ติดตั้ง Zorju Community";
        AutoScaleMode=AutoScaleMode.None;DoubleBuffered=true;
        var area=Screen.FromPoint(Cursor.Position).WorkingArea;
        using(var g=CreateGraphics())factor=Math.Min(g.DpiX/96f,Math.Min((area.Width-24)/914f,(area.Height-24)/550f));
        ClientSize=new Size((int)(914*factor),(int)(550*factor));
        using(var shape=Round(0,0,Width,Height,21*factor))Region=new Region(shape);
        FormClosing+=(s,e)=>e.Cancel=busy;
        KeyDown+=(s,e)=>{if(!busy&&e.KeyCode==Keys.Escape)Close();if(!busy&&e.KeyCode==Keys.Enter)Begin();};
        MouseMove+=(s,e)=>{
            var pt=new Point((int)(e.X/factor),(int)(e.Y/factor));
            bool next=action.Contains(pt)&&!busy,x=close.Contains(pt)&&!busy;
            if(next!=over||x!=xover){over=next;xover=x;Cursor=x||next?Cursors.Hand:Cursors.Default;Invalidate();}
        };
        MouseDown+=(s,e)=>{
            if(e.Button!=MouseButtons.Left)return;
            var pt=new Point((int)(e.X/factor),(int)(e.Y/factor));
            if(close.Contains(pt)){if(!busy)Close();}
            else if(action.Contains(pt)){if(!busy)Begin();}
            else{ReleaseCapture();SendMessage(Handle,0xA1,2,0);}
        };
    }
    void Report(int value,string line){
        BeginInvoke(new Action(()=>{status=line;progress=value;Invalidate();}));
    }
    async void Begin(){
        if(done){
            if(!remove)Process.Start(new ProcessStartInfo(Install.Target(Install.Home)){WorkingDirectory=Path.GetDirectoryName(Install.Target(Install.Home))});
            Close();return;
        }
        busy=true;error="";progress=1;status="กำลังเตรียมออฟฟิศ";Invalidate();
        try{
            await Task.Run(()=>{if(remove)Install.Remove(Install.Home,false);else Install.Apply(Install.Home,false,Report);});
            done=true;
        }catch(Exception ex){
            error=ex is IOException&&!ex.Message.Contains(@"\")?ex.Message:"ตรวจการเชื่อมต่อและสิทธิ์เขียนไฟล์ แล้วลองอีกครั้ง";
        }finally{busy=false;Invalidate();}
    }
    static GraphicsPath Round(float x,float y,float w,float h,float r){
        var p=new GraphicsPath();float d=2*r;
        p.AddArc(x,y,d,d,180,90);p.AddArc(x+w-d,y,d,d,270,90);
        p.AddArc(x+w-d,y+h-d,d,d,0,90);p.AddArc(x,y+h-d,d,d,90,90);p.CloseFigure();return p;
    }
    void Box(Graphics g,Color color,int x,int y,int width,int height,int radius){
        using(var b=new SolidBrush(color))using(var p=Round(x,y,width,height,radius))g.FillPath(b,p);
    }
    static void Write(Graphics g,string value,int x,int y,int width,int height,float size,Color color,bool bold=false,bool center=false,string font="Leelawadee UI"){
        using(var f=new Font(font,size,bold?FontStyle.Bold:FontStyle.Regular,GraphicsUnit.Pixel))
        using(var b=new SolidBrush(color))
        using(var format=new StringFormat{Alignment=center?StringAlignment.Center:StringAlignment.Near,LineAlignment=StringAlignment.Center})
            g.DrawString(value,f,b,new RectangleF(x,y,width,height),format);
    }
    protected override void OnPaint(PaintEventArgs e){
        var g=e.Graphics;g.ScaleTransform(factor,factor);
        g.SmoothingMode=SmoothingMode.AntiAlias;
        g.InterpolationMode=InterpolationMode.HighQualityBicubic;
        g.TextRenderingHint=System.Drawing.Text.TextRenderingHint.AntiAliasGridFit;
        using(var bg=new LinearGradientBrush(new Rectangle(0,0,914,550),Color.FromArgb(51,94,87),Color.FromArgb(12,40,46),60f))
            g.FillRectangle(bg,0,0,914,550);
        using(var b=new SolidBrush(sage)){
            g.FillPie(b,42,72,26,22,0,180);g.FillPie(b,63,58,31,26,90,180);
        }
        Write(g,"Zorju",93,31,181,86,48,cream,true,false,"Georgia");
        Write(g,"C O M M U N I T Y",252,61,240,37,13,sage,true,false,"Segoe UI");
        g.DrawImage(room,12,107,514,366);
        Write(g,"WINDOWS  x64     /     "+VersionText,44,485,300,36,13,sage,true,false,"Segoe UI");
        Write(g,"Powered by Zorju",348,485,157,36,15,gold,false,true,"Georgia");
        if(!busy)Write(g,"×",859,4,46,38,26,xover?gold:cream,false,true);
        Box(g,Color.FromArgb(197,137,81),534,59,358,448,28);
        Box(g,cream,534,53,358,448,28);
        Box(g,Color.FromArgb(227,237,211),569,88,158,32,15);
        Write(g,"ฟรี  ·  Open source",569,88,158,32,15,leaf,true,true);
        string title=remove?(done?"ถอนการติดตั้งแล้ว":"ถอนการติดตั้ง"):done?"พร้อมเปิดออฟฟิศ":busy?"กำลังติดตั้ง…":error!=""?"ยังติดตั้งไม่สำเร็จ":upgrade?"อัปเดตออฟฟิศ":"เปิดออฟฟิศของคุณ";
        Write(g,title,567,131,298,60,28,ink,true);
        if(busy){
            Write(g,status,569,205,284,82,18,ink,true);
            Box(g,Color.FromArgb(228,219,195),569,303,288,12,6);
            Box(g,leaf,569,303,Math.Max(12,288*progress/100),12,6);
            Write(g,"โปรดเปิดหน้าต่างนี้ไว้จนเสร็จ",569,321,288,49,15,ink);
        }else if(error!=""){
            Write(g,error,569,192,286,172,17,Color.FromArgb(155,61,38));
        }else if(remove||done){
            Write(g,remove?"เก็บออฟฟิศ บทสนทนา ผลงาน และโมเดลของคุณไว้ในเครื่อง":upgrade?"อัปเดตเรียบร้อยแล้ว เปิดออฟฟิศเดิมแล้วเลือกสมองได้ในหน้าตั้งค่า":"ตั้งชื่อออฟฟิศ สร้างพนักงานคนแรก แล้วเลือกสมองที่เหมาะกับเครื่องนี้ได้เลย",569,191,284,130,19,ink);
            if(!remove)Write(g,"เปิดครั้งถัดไปจากเมนู Start",569,317,288,40,16,leaf,true);
        }else{
            string[] lines=upgrade?new[]{"ตรวจไฟล์และอัปเดตโปรแกรม","เก็บพนักงานและผลงานเดิม","เปิดจากเมนู Start ได้ทันที"}:new[]{"ติดตั้งสำหรับคุณบนเครื่องนี้","ดาวน์โหลดระบบเสียงภาษาไทย","เลือกสมอง AI เมื่อเข้าออฟฟิศ"};
            for(int i=0;i<3;i++){
                Box(g,Color.FromArgb(244,222,173),569,202+45*i,28,28,14);
                Write(g,(i+1).ToString(),569,201+45*i,28,28,15,ink,true,true);
                Write(g,lines[i],607,196+45*i,255,40,16,ink,true);
            }
            Write(g,Install.WebView()?"ใช้อินเทอร์เน็ต  ·  พื้นที่ว่าง 2 GB":"จะติดตั้ง WebView2 ด้วย  ·  ว่าง 2 GB",569,333,288,39,15,leaf);
        }
        Box(g,Color.FromArgb(21,65,55),569,394,288,56,15);
        Box(g,busy?Color.FromArgb(86,123,105):over?Color.FromArgb(44,126,92):leaf,569,390,288,56,15);
        string caption=busy?progress+"%":done?(remove?"ปิด":"เข้าออฟฟิศ  →"):error!=""?"ลองอีกครั้ง":remove?"ยืนยันถอนการติดตั้ง":upgrade?"อัปเดต Zorju  →":"ติดตั้ง Zorju  →";
        Write(g,caption,569,390,288,56,20,cream,true,true);
        Write(g,"Zorju Community    ·    MIT",569,452,288,38,13,leaf,false,true,"Segoe UI");
    }
}
