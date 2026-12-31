// Only read the Office object model. All edits and saves use the same Windows input queue as physical desktop actions.
using System;
using System.IO;
using System.Drawing;
using System.Text;
using System.Runtime.InteropServices;
using System.Diagnostics;
using System.Collections.Generic;
using System.Text.RegularExpressions;
using System.Threading;
partial class WindowBridge {
    [DllImport("oleacc.dll")] static extern int AccessibleObjectFromWindow(IntPtr h,uint id,ref Guid iid,[MarshalAs(UnmanagedType.Interface)]out object obj);
    [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr h,EnumProc cb,IntPtr param);
    static string ClassOf(IntPtr h){
        var b=new StringBuilder(200);GetClassName(h,b,b.Capacity);return b.ToString();
    }
    static void CheckOffice(bool ok,string reason){if(!ok)throw new InvalidOperationException(reason);}
    [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr hwnd);
    sealed class Paper {
        public IntPtr view,root;
        public bool excel;
        public dynamic window,doc;
        public Rectangle bounds;
        public string file;
        public int pid;
        public Paper(IntPtr h,Request r){
            pid=r.pid;root=h;file=r.document;
            excel=String.Equals(Path.GetFileName(r.path),"excel.exe",StringComparison.OrdinalIgnoreCase);
            CheckOffice(excel||String.Equals(Path.GetFileName(r.path),"winword.exe",StringComparison.OrdinalIgnoreCase),"process");
            CheckOffice(ClassOf(h)==(excel?"XLMAIN":"OpusApp") && Eligible(h,pid),"main");
            CheckOffice(Regex.IsMatch(Path.GetFileName(file),excel?@"^Zorju-[0-9a-f]{12}\.xlsx$":@"^Zorju-[0-9a-f]{12}\.docx$")&&File.Exists(file),"filename");
            EnumChildWindows(h,delegate(IntPtr c,IntPtr _){
                if(ClassOf(c)==(excel?"EXCEL7":"_WwG") && Eligible(c,pid)){view=c;return false;}
                return true;
            },IntPtr.Zero);
            CheckOffice(view!=IntPtr.Zero,"view");
            Guid id=new Guid("00020400-0000-0000-C000-000000000046");
            object obj;
            CheckOffice(AccessibleObjectFromWindow(view,0xfffffff0,ref id,out obj)==0 && obj!=null,"object");
            window=obj;
            doc=excel?window.ActiveSheet.Parent:window.Document;
            Identity();
            Point loc=Point.Empty;
            CheckOffice(GetClientRect(view,out bounds)&&ClientToScreen(view,ref loc),"location");
            bounds.Location=loc;
        }
        public void Identity(){
            CheckOffice(IsWindowEnabled(root)&&Eligible(view,pid)&&IsChild(root,view),"modal");
            string path=doc.FullName;
            CheckOffice(string.Equals(path,file,StringComparison.OrdinalIgnoreCase)&&!(bool)doc.ReadOnly,"document");
            if(excel){
                CheckOffice((int)doc.Worksheets.Count==1 && (string)window.ActiveSheet.Name=="Data","sheet");
            }else CheckOffice((int)doc.ProtectionType==-1,"protected");
        }
        public string Selected(){
            return excel?(string)window.ActiveCell.Address[false,false]:"page";
        }
        public string Read(string cell){
            if(!excel)return ((string)doc.Content.Text).TrimEnd('\r');
            CheckOffice(Regex.IsMatch(cell,@"^[A-H](?:[1-9]|1[0-9]|20)$"),"address");
            return Convert.ToString(window.ActiveSheet.Range[cell].Formula,System.Globalization.CultureInfo.InvariantCulture);
        }
        public Point Spot(string cell){
            Point pt;
            if(excel){
                dynamic range=window.ActiveSheet.Range[cell];
                // Range geometry is in points. Some Excel versions apply zoom but
                // treat offsets as logical pixels. Always hit-test before accepting.
                double left=(double)range.Left+(double)range.Width*.5;
                double top=(double)range.Top+(double)range.Height*.5;
                double scale=GetDpiForWindow(view)*Convert.ToDouble(window.Zoom)/7200.0;
                int x0=window.PointsToScreenPixelsX(0),y0=window.PointsToScreenPixelsY(0);
                foreach(var candidate in new Point[]{
                    new Point(x0+(int)(left*scale),y0+(int)(top*scale)),
                    new Point(window.PointsToScreenPixelsX((int)left),window.PointsToScreenPixelsY((int)top))
                }){
                    if(!bounds.Contains(candidate))continue;
                    dynamic hit=window.RangeFromPoint(candidate.X,candidate.Y);
                    if((object)hit!=null && (string)hit.Address[false,false]==cell)return candidate;
                }
                throw new InvalidOperationException("cell not visible "+cell);
            }else{
                int left,top,width,height;
                window.GetPoint(out left,out top,out width,out height,doc.Range(0,1));
                pt=new Point(left+3,top+Math.Max(1,height/2));
                CheckOffice(bounds.Contains(pt),"outside page");
            }
            return pt;
        }
    }
    static int PaperAction(Process p,IntPtr h,Request r){
        var paper=new Paper(h,r);
        string cell=r.cell??"A1";
        if(r.action=="paperFocus"){
            // Some Office windows draw the entire title bar in their client area.
            // Focus via an exposed, verified blank page instead of the ribbon.
            IntPtr before=GetForegroundWindow();
            CheckOffice(!r.foreground&&r.physical&&r.last.HasValue&&before.ToInt64().ToString()==r.token,"foreground");
            string target=paper.excel?"A1":"page";
            CheckOffice((bool)paper.doc.Saved&&paper.Read(target).Trim()=="","expected blank document");
            var pt=paper.Spot(target);
            var screen=new Rectangle(GetSystemMetrics(76),GetSystemMetrics(77),GetSystemMetrics(78),GetSystemMetrics(79));
            var batch=new Input[]{Move(pt,screen),Pointer(2),Pointer(4)};
            paper.Identity();
            CheckOffice(Idle(before,r.last.Value)&&screen.Contains(pt)&&WindowFromPoint(pt)==paper.view,"covered");
            CheckOffice(SendInput(3,batch,Marshal.SizeOf(typeof(Input)))==3,"activation");
            uint last=Last();
            Thread.Sleep(220);
            CheckOffice(Idle(h,last),"activation failed");
            return Respond(new{last=last,clicks=1});
        }
        if(r.action=="paperState"){
            var spot=paper.Spot(cell);
            var box=paper.bounds;
            return Respond(new{cell=paper.Selected(),x=spot.X,y=spot.Y,box=new int[]{box.Left,box.Top,box.Right,box.Bottom},
                value=paper.Read(cell),saved=(bool)paper.doc.Saved});
        }
        return EditPaper(paper,p,h,r);
    }
    static void Submit(Paper paper,ref uint tick,List<Input> batch){
        paper.Identity();
        CheckOffice(Idle(paper.root,tick),"interrupted");
        CheckOffice(SendInput((uint)batch.Count,batch.ToArray(),Marshal.SizeOf(typeof(Input)))==batch.Count,"input");
        tick=Last();
    }
    static void Aim(Paper paper,Point pt,ref uint tick){
        var screen=new Rectangle(GetSystemMetrics(76),GetSystemMetrics(77),GetSystemMetrics(78),GetSystemMetrics(79));
        IntPtr hit=WindowFromPoint(pt);
        CheckOffice(screen.Contains(pt)&&paper.bounds.Contains(pt)&&(hit==paper.view||IsChild(paper.view,hit)),"covered");
        Submit(paper,ref tick,new List<Input>{Move(pt,screen),Pointer(2),Pointer(4)});
        Thread.Sleep(105);
    }
    static void CheckFocus(Paper paper,uint tick){
        int pid;
        var gui=new Gui{size=Marshal.SizeOf(typeof(Gui))};
        CheckOffice(GetGUIThreadInfo(GetWindowThreadProcessId(paper.root,out pid),ref gui)&&gui.active==paper.root&&
            pid==paper.pid&&gui.capture==IntPtr.Zero&&gui.move==IntPtr.Zero&&gui.menu==IntPtr.Zero&&Idle(paper.root,tick),"focus");
        CheckOffice(gui.focus==paper.view||IsChild(paper.view,gui.focus),"keyboard focus "+ClassOf(gui.focus));
    }
    static int EditPaper(Paper paper,Process p,IntPtr h,Request r){
        CheckOffice(r.foreground&&r.physical&&r.last.HasValue&&r.rows!=null&&r.rows.Length>0&&r.rows.Length<=12,"input format");
        uint tick=r.last.Value;
        string cell=r.cell;
        int row=1,col=0;
        if(paper.excel){
            CheckOffice(Regex.IsMatch(cell,@"^[A-H](?:[1-9]|1[0-9]|20)$"),"cell");
            col=cell[0]-'A';row=int.Parse(cell.Substring(1));
        }else CheckOffice(cell=="page"&&paper.Read(cell).Trim()=="","expected a blank page");
        var planned=new List<Tuple<string,Point,string>>();
        int chars=0;
        for(int i=0;i<r.rows.Length;i++){
            var line=r.rows[i];
            CheckOffice(line!=null&&line.Length>=1&&line.Length<=(paper.excel?6:1),"columns");
            for(int j=0;j<line.Length;j++){
                string t=line[j];chars+=t.Length;
                CheckOffice(t.Length>0&&t.Length<=(paper.excel?65:300)&&chars<=1200&&!Regex.IsMatch(t,@"[\x00-\x1f\x7f]"),"text");
                if(paper.excel){
                    if(Regex.IsMatch(t.TrimStart(),@"^[-+=@]"))
                        CheckOffice(Regex.IsMatch(t,@"^(-\d+(\.\d+)?|=SUM\([A-H]\d{1,2}:[A-H]\d{1,2}\))$"),"formula");
                    string address=((char)('A'+col+j)).ToString()+(row+i);
                    CheckOffice(paper.Read(address)=="","nonempty cell");
                    planned.Add(Tuple.Create(address,paper.Spot(address),t));
                }
            }
        }
        int clicks=0;
        if(!paper.excel){
            var text=new StringBuilder();
            foreach(var line in r.rows){if(text.Length>0)text.Append('\r');text.Append(line[0]);}
            planned.Add(Tuple.Create("page",paper.Spot("page"),text.ToString()));
        }
        foreach(var item in planned){
            var point=paper.Spot(item.Item1);
            CheckOffice(point==item.Item2,"moved");
            Aim(paper,point,ref tick);clicks++;
            CheckFocus(paper,tick);
            CheckOffice(paper.Selected()==item.Item1 && paper.Read(item.Item1).Trim()=="","selection");
            var events=new List<Input>();
            foreach(char ch in item.Item3){
                if(ch=='\r')Press(events,13,0,0);
                else Press(events,0,ch,4);
            }
            if(paper.excel)Press(events,13,0,0);
            Submit(paper,ref tick,events);
            Thread.Sleep(paper.excel?125:360);
            bool matches=false;
            for(int i=0;i<12;i++){
                try{
                    string read=paper.Read(item.Item1).Trim();
                    if(read==item.Item3.Trim()){matches=true;break;}
                }catch(COMException){}
                Thread.Sleep(110);
            }
            CheckOffice(matches,"unexpected document text at "+item.Item1);
        }
        CheckFocus(paper,tick);
        var save=new List<Input>();
        save.Add(new Input{kind=1,value=new Payload{key=new Key{key=17}}});
        Press(save,83,0,0);
        save.Add(new Input{kind=1,value=new Payload{key=new Key{key=17,flags=2}}});
        Submit(paper,ref tick,save);
        Thread.Sleep(460);
        for(int i=0;i<18;i++){
            try{if((bool)paper.doc.Saved)break;}catch(COMException){}
            Thread.Sleep(150);
        }
        paper.Identity();
        CheckOffice((bool)paper.doc.Saved&&Idle(h,tick),"save not confirmed");
        return Respond(new{last=tick,clicks=clicks,characters=chars,saved=true});
    }
}