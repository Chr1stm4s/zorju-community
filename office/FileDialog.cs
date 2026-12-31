// Standard Windows Save As / Export dialogs only. Never automate overwrite or credential prompts.
using System;
using System.Linq;
using System.Windows.Automation;
using System.Threading;
using System.Text.RegularExpressions;
using System.IO;

partial class WindowBridge {
    static AutomationElement[] Controls(AutomationElement root,ControlType kind){
        return root.FindAll(TreeScope.Descendants,new PropertyCondition(
            AutomationElement.ControlTypeProperty,kind)).Cast<AutomationElement>().ToArray();
    }
    static bool OwnDialog(IntPtr dialog,Request r){
        if(!r.physical || !r.foreground || !r.last.HasValue || !Idle(dialog,r.last.Value)
           || ClassOf(dialog)!="#32770" || !Eligible(dialog,r.pid) || !IsWindowEnabled(dialog))return false;
        IntPtr owner=GetWindow(dialog,4);
        for(int n=0;owner!=IntPtr.Zero && n<6;n++){
            int pid;
            GetWindowThreadProcessId(owner,out pid);
            if(pid!=r.pid)return false;
            if(owner.ToInt64().ToString()==r.token)return true;
            owner=GetWindow(owner,4);
        }
        return false;
    }
    static bool Ready(AutomationElement el,int pid){
        return el.Current.ProcessId==pid && el.Current.IsEnabled && !el.Current.IsOffscreen && !el.Current.IsPassword;
    }
    static int FileDialog(IntPtr h,Request r){
        if(!OwnDialog(h,r))return 3;
        var root=AutomationElement.FromHandle(h);
        if(!Regex.IsMatch(root.Current.Name,@"(?i)^(save( as)?|save a copy|export|publish|บันทึก|ส่งออก|จัดพิมพ์)")||Private(root))return 4;
        string path=r.document;
        if(!Path.IsPathRooted(path)||Path.GetFullPath(path)!=path||path.StartsWith(@"\\")||!Directory.Exists(Path.GetDirectoryName(path))
          ||!Regex.IsMatch(Path.GetFileName(path),@"^Zorju-[0-9a-f]{12}\.(pdf|pptx|xlsx|docx|txt|csv|rtf|png|jpg|jpeg|bmp|webp|odt|odp|ods|svg)$")
          ||File.Exists(path)||Directory.Exists(path))return 4;
        string ext=Path.GetExtension(path);
        var picker=Controls(root,ControlType.ComboBox).SingleOrDefault(x=>Ready(x,r.pid)&&
            (x.Current.AutomationId=="FileTypeControlHost"||x.Current.AutomationId=="1136"||Regex.IsMatch(x.Current.Name,@"(?i)save as type|file type|ชนิดไฟล์|บันทึกเป็นชนิด")));
        if(picker==null)throw new InvalidOperationException("format control");
        var expand=(ExpandCollapsePattern)picker.GetCurrentPattern(ExpandCollapsePattern.Pattern);
        if(!OwnDialog(h,r))return 3;
        expand.Expand();
        Thread.Sleep(220);
        var entries=Controls(picker,ControlType.ListItem);
        if(entries.Length==0)entries=Controls(root,ControlType.ListItem).Where(x=>x.Current.Name.Contains("*.")).ToArray();
        var option=entries.FirstOrDefault(x=>Regex.IsMatch(x.Current.Name,@"(?i)\*"+Regex.Escape(ext)+@"(?=[);,\s]|$)"));
        if(option==null)throw new InvalidOperationException("format not offered "+entries.Length);
        string selected=option.Current.Name;
        if(!OwnDialog(h,r)||option.Current.ProcessId!=r.pid)return 3;
        ((SelectionItemPattern)option.GetCurrentPattern(SelectionItemPattern.Pattern)).Select();
        if(expand.Current.ExpandCollapseState==ExpandCollapseState.Expanded)expand.Collapse();
        Thread.Sleep(380);
        if(!OwnDialog(h,r))return 3;
        var selection=(SelectionPattern)picker.GetCurrentPattern(SelectionPattern.Pattern);
        if(!selection.Current.GetSelection().Any(x=>x.Current.Name==selected))throw new InvalidOperationException("format confirmation");
        foreach(var el in Controls(root,ControlType.CheckBox)){
            if(!Ready(el,r.pid)||!Regex.IsMatch(el.Current.Name,@"(?i)open .*after|view .*after|เปิด.*หลัง"))continue;
            var toggle=(TogglePattern)el.GetCurrentPattern(TogglePattern.Pattern);
            if(toggle.Current.ToggleState==ToggleState.On)toggle.Toggle();
            if(toggle.Current.ToggleState!=ToggleState.Off)return 4;
        }
        var name=Controls(root,ControlType.Edit).SingleOrDefault(x=>Ready(x,r.pid)&&
            (x.Current.AutomationId=="1001"||x.Current.AutomationId=="1152"||Regex.IsMatch(x.Current.Name,@"(?i)^(file name|ชื่อไฟล์):?$")));
        if(name==null)throw new InvalidOperationException("name field");
        var text=(ValuePattern)name.GetCurrentPattern(ValuePattern.Pattern);
        if(!OwnDialog(h,r))return 3;
        text.SetValue(path);
        Thread.Sleep(180);
        var save=Controls(root,ControlType.Button).SingleOrDefault(x=>Ready(x,r.pid)&&x.Current.AutomationId=="1"&&
            Regex.IsMatch(x.Current.Name.Replace("&",""),@"(?i)^(save|publish|export|บันทึก|จัดพิมพ์|ส่งออก)$"));
        if(save==null)throw new InvalidOperationException("save button");
        if(!OwnDialog(h,r)||text.Current.Value!=path||File.Exists(path)||Directory.Exists(path)
           ||!selection.Current.GetSelection().Any(x=>x.Current.Name==selected))return 3;
        ((InvokePattern)save.GetCurrentPattern(InvokePattern.Pattern)).Invoke();
        return Respond(new{format=selected});
    }
}
