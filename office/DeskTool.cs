// Two standalone, local-only scratch windows. No file, clipboard, web or command handler.
using System;
using System.Drawing;
using System.Globalization;
using System.Text.RegularExpressions;
using System.Windows.Forms;

class DeskTool : Form {
#if CALC
    readonly bool calc=true;
#else
    readonly bool calc=false;
#endif
    string content="", answer="";
    readonly Rectangle button = new Rectangle(34,209,452,62);
    readonly Color ink=Color.FromArgb(30,51,65);
    readonly Color accent;
    public DeskTool(){
        Font=new Font("Segoe UI",12);
        ClientSize=new Size(520,390);
        StartPosition=FormStartPosition.Manual;
        var screen=Screen.PrimaryScreen.WorkingArea;
        Location=new Point(screen.Left+Math.Max(0,(screen.Width-1080)/2)+(calc?0:550),screen.Top+Math.Max(0,(screen.Height-430)/2));
        FormBorderStyle=FormBorderStyle.FixedSingle;
        MaximizeBox=false;DoubleBuffered=true;
        BackColor=Color.FromArgb(250,249,245);
        accent=calc?Color.FromArgb(13,109,100):Color.FromArgb(171,78,32);
        UpdateView();
    }
    void UpdateView(){
        Text=calc?"SumPad"+(answer!=""?" | "+answer:""):"DraftPad";
        AccessibleDescription=content;
        AccessibleName=calc?Text:"DraftPad | "+content;
        Invalidate();
    }
    void Draw(Graphics g,string s,float sz,Color color,Rectangle bounds,bool strong){
        using(var font=new Font("Segoe UI",sz,strong?FontStyle.Bold:FontStyle.Regular))
        using(var brush=new SolidBrush(color))g.DrawString(s,font,brush,bounds);
    }
    protected override void OnPaint(PaintEventArgs e){
        var g=e.Graphics;
        g.Clear(BackColor);
        Draw(g,calc?"ZORJU    /    CALCULATOR":"ZORJU    /    DRAFT",11,accent,new Rectangle(32,21,460,30),true);
        Draw(g,calc?"SumPad":"DraftPad",25,ink,new Rectangle(30,49,460,55),true);
        var pad=new Rectangle(34,121,452,calc?70:204);
        g.FillRectangle(Brushes.White,pad);
        g.DrawRectangle(Pens.LightGray,pad);
        Draw(g,content==""?(calc?"Type an expression":"Type a note"):content,content.Length>24?14:21,
            content==""?Color.Gray:ink,new Rectangle(45,133,430,calc?54:183),false);
        if(calc){
            using(var b=new SolidBrush(accent))g.FillRectangle(b,button);
            Draw(g,"Calculate",16,Color.White,new Rectangle(195,224,240,44),true);
            Draw(g,"Result",12,Color.Gray,new Rectangle(34,310,130,42),false);
            Draw(g,answer==""?"—":answer,answer.Length>12?15:23,ink,new Rectangle(140,298,350,80),true);
        }else Draw(g,"Local draft    /    "+content.Length+" characters",11,accent,new Rectangle(32,342,465,38),false);
    }
    void Compute(){
        var m=Regex.Match(content,@"^\s*([+-]?\d+(?:\.\d+)?)\s*([-+*/×÷])\s*([+-]?\d+(?:\.\d+)?)\s*$");
        try {
            decimal a=decimal.Parse(m.Groups[1].Value,CultureInfo.InvariantCulture), b=decimal.Parse(m.Groups[3].Value,CultureInfo.InvariantCulture);
            var op=m.Groups[2].Value;
            answer=(op=="+"?a+b:op=="-"?a-b:op=="*"||op=="×"?a*b:a/b).ToString(CultureInfo.InvariantCulture);
        }catch(ArithmeticException){answer="Error";}catch(FormatException){answer="Error";}
        UpdateView();
    }
    protected override void OnMouseUp(MouseEventArgs e){
        if(calc&&button.Contains(e.Location)&&e.Button==MouseButtons.Left)Compute();
        base.OnMouseUp(e);
    }
    protected override void OnKeyPress(KeyPressEventArgs e){
        if(e.KeyChar=='\r' && calc){Compute();return;}
        if(e.KeyChar=='\b'){if(content.Length>0)content=content.Substring(0,content.Length-1);}
        else if(!Char.IsControl(e.KeyChar)&&content.Length<(calc?28:140))content+=e.KeyChar;
        else return;
        answer="";UpdateView();
    }
    [STAThread] static void Main(){
        Application.EnableVisualStyles();Application.Run(new DeskTool());
    }
}