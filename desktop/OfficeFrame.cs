using System.Runtime.InteropServices;

// Keep the caption outside the WebView so it stays usable over modal game menus.
internal sealed class OfficeFrame : Panel {
    [DllImport("user32.dll")] static extern bool ReleaseCapture();
    [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr h,int m,int w,int l);
    readonly Form host;
    public OfficeFrame(Form form){
        host=form;
        Dock=DockStyle.Top;
        Height=34;
        BackColor=Color.FromArgb(17,48,50);
        ForeColor=Color.Cornsilk;
        DoubleBuffered=true;
        foreach(var (symbol,name,action) in new (string,string,Action)[]{
            ("—","ย่อ",()=>host.WindowState=FormWindowState.Minimized),
            ("□","ขยายหรือคืนขนาด",Toggle),
            ("×","ปิด",host.Close)}){
            var b=new Button{Dock=DockStyle.Right,Width=48,Text=symbol,AccessibleName=name,
                Font=new Font("Segoe UI",13),FlatStyle=FlatStyle.Flat,TabStop=false,Cursor=Cursors.Hand};
            b.FlatAppearance.BorderSize=0;
            b.FlatAppearance.MouseOverBackColor=symbol=="×"?Color.FromArgb(174,75,51):Color.FromArgb(46,89,84);
            b.Click+=(_,_)=>action();Controls.Add(b);
        }
        host.TextChanged+=(_,_)=>Invalidate();
        MouseDoubleClick+=(_,_)=>Toggle();
        MouseDown+=(_,e)=>{
            if(e.Button!=MouseButtons.Left||e.Clicks!=1)return;
            ReleaseCapture();SendMessage(host.Handle,0xA1,2,0);
        };
    }
    void Toggle(){
        host.WindowState=host.WindowState==FormWindowState.Maximized?FormWindowState.Normal:FormWindowState.Maximized;
    }
    protected override void OnPaint(PaintEventArgs e){
        base.OnPaint(e);
        var r=new Rectangle(16,0,Width-180,Height);
        TextRenderer.DrawText(e.Graphics,host.Text,Font,r,Color.Wheat,TextFormatFlags.EndEllipsis|TextFormatFlags.VerticalCenter|TextFormatFlags.NoPrefix);
    }
}