using System;
using System.Reflection;
using System.Drawing;
using System.Windows.Forms;
using System.IO;
using System.Diagnostics;
class Check {
    [STAThread]static void Main(string[] args){
        var qa=Directory.CreateDirectory("office/build/test-"+Guid.NewGuid().ToString("N")).FullName;
        Console.WriteLine(qa);
        string home=Path.Combine(qa,"Programs");
        var asm=Assembly.LoadFrom(Path.GetFullPath("dist/ZorjuSetup.exe"));
        var install=asm.GetType("Install");
        const BindingFlags flags=BindingFlags.Static|BindingFlags.NonPublic;
        using(var form=(Form)Activator.CreateInstance(asm.GetType("Setup"),new object[]{false}))
        using(var bitmap=new Bitmap(form.Width,form.Height)){
            form.DrawToBitmap(bitmap,form.ClientRectangle);
            bitmap.Save(Path.Combine(qa,"setup.png"),System.Drawing.Imaging.ImageFormat.Png);
        }
        if(Array.IndexOf(args,"--preview")>=0)return;
        if(Array.IndexOf(args,"--reuse")>=0){
            var folder=Directory.CreateDirectory(Path.Combine(home,"app","models"));
            File.Copy("dist/Remove.exe",Path.Combine(home,"app","Remove.exe"));
            foreach(var file in Directory.GetFiles("office/models"))File.Copy(file,Path.Combine(folder.FullName,Path.GetFileName(file)));
        }
        Action<int,string> status=(n,label)=>Console.WriteLine(n+" "+label);
        var apply=install.GetMethod("Apply",flags);
        apply.Invoke(null,new object[]{home,true,status});
        var info=new ProcessStartInfo(Path.Combine(home,"app","Zorju.exe"),"--office-smoke \""+qa+"\\office.png\""){
            WindowStyle=ProcessWindowStyle.Hidden,WorkingDirectory=qa,UseShellExecute=false};
        info.EnvironmentVariables["LOCALAPPDATA"]=qa;
        using(var p=Process.Start(info)){
            if(!p.WaitForExit(75000)||p.ExitCode!=0)throw new Exception("App smoke failed");
        }
        Console.WriteLine("Fresh launch OK");
        apply.Invoke(null,new object[]{home,true,status});
        Console.WriteLine("Upgrade OK");
        var user=Path.Combine(home,"app","keep.txt");
        File.WriteAllText(user,"user file");
        install.GetMethod("Remove",flags).Invoke(null,new object[]{home,true});
        if(!File.Exists(user)||File.Exists(Path.Combine(home,"app","Zorju.exe")))throw new Exception("Unexpected removal");
        Console.WriteLine("Scoped removal OK");
    }
}
