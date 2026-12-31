using System;
using System.IO;
using System.Linq;
using System.Net;
using System.Reflection;
using System.Security.Cryptography;
using System.Diagnostics;
using System.Text;
using System.Windows.Forms;
using Microsoft.Win32;

internal static class Install {
    const string Key=@"Software\Microsoft\Windows\CurrentVersion\Uninstall\ZorjuCommunity";
    const string App="Zorju Community";
    internal static readonly string Home=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs",App);
    internal static string Target(string home){return Path.Combine(home,"app","Zorju.exe");}
    internal static bool WebView(){
        const string edge=@"\Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}";
        foreach(string key in new[]{@"HKEY_LOCAL_MACHINE"+edge.Replace(@"Software\",@"Software\WOW6432Node\"),"HKEY_CURRENT_USER"+edge}){
            Version v;
            if(Version.TryParse((string)Registry.GetValue(key,"pv",null),out v)&&v.Major>0)return true;
        }
        return false;
    }
    static int Run(string file,string args,string dir,Action<string> output,int seconds){
        var info=new ProcessStartInfo(file,args){UseShellExecute=false,CreateNoWindow=true,WorkingDirectory=dir,
            RedirectStandardOutput=true,StandardOutputEncoding=Encoding.UTF8};
        using(var p=new Process{StartInfo=info}){
            p.OutputDataReceived+=(s,e)=>{if(e.Data!=null)output(e.Data);};
            p.Start();p.BeginOutputReadLine();
            if(!p.WaitForExit(seconds*1000)){p.Kill();throw new IOException("ใช้เวลานานเกินไป ตรวจการเชื่อมต่อแล้วลองใหม่");}
            p.WaitForExit();return p.ExitCode;
        }
    }
    static void EnsureWebView(string stage){
        string file=Path.Combine(stage,"MicrosoftEdgeWebview2Setup.exe");
        using(var client=new WebClient())client.DownloadFile("https://go.microsoft.com/fwlink/p/?LinkId=2124703",file);
        using(var handle=File.OpenRead(file)){
            const string check="$s=Microsoft.PowerShell.Security\\Get-AuthenticodeSignature -LiteralPath '.\\MicrosoftEdgeWebview2Setup.exe'; if ($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notmatch '(^|, )O=Microsoft Corporation(,|$)'){exit 1}";
            if(Run(Path.Combine(Environment.SystemDirectory,@"WindowsPowerShell\v1.0\powershell.exe"),"-NoProfile -NonInteractive -Command \""+check+"\"",stage,_=>{},60)!=0)
                throw new IOException("ตรวจสอบผู้เผยแพร่ WebView2 ไม่ผ่าน");
            if(Run(file,"/silent /install",stage,_=>{},600)!=0||!WebView())throw new IOException("ติดตั้ง Microsoft WebView2 ไม่สำเร็จ");
        }
        File.Delete(file);
    }
    static readonly string[] Assets={"Zorju.exe","OfficeRuntime.exe","LICENSE","Three-LICENSE.txt","Anuphan-OFL.txt","THIRD_PARTY.md","Notices.txt","Remove.exe"};
    static readonly string[] Models={"small-decoder.int8.onnx","small-encoder.int8.onnx","small-tokens.txt","vad.onnx","speaker.onnx"};
    static void Guard(string dir){
        if(Directory.Exists(dir)&&(File.GetAttributes(dir)&FileAttributes.ReparsePoint)!=0)
            throw new IOException("โฟลเดอร์ติดตั้งเป็นทางลัด กรุณาตรวจสอบ");
    }
    static void Clear(string dir){
        if(!Directory.Exists(dir))return;
        Guard(dir);
        var models=Path.Combine(dir,"models");Guard(models);
        if(Directory.Exists(models)){
            foreach(var name in Models)File.Delete(Path.Combine(models,name));
            if(!Directory.EnumerateFileSystemEntries(models).Any())Directory.Delete(models);
        }
        foreach(var name in Assets)File.Delete(Path.Combine(dir,name));
        if(!Directory.EnumerateFileSystemEntries(dir).Any())Directory.Delete(dir);
    }
    static void Link(string home,bool remove){
        string link=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs),App+".lnk");
        dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic shortcut=shell.CreateShortcut(link);
        if(remove){
            if(String.Equals(shortcut.TargetPath,Target(home),StringComparison.OrdinalIgnoreCase))File.Delete(link);
            Registry.CurrentUser.DeleteSubKey(Key,false);
            return;
        }
        shortcut.TargetPath=Target(home);shortcut.WorkingDirectory=Path.GetDirectoryName(Target(home));shortcut.Save();
        using(var k=Registry.CurrentUser.CreateSubKey(Key)){
            k.SetValue("DisplayName",App);k.SetValue("DisplayVersion",Setup.VersionText);
            k.SetValue("Publisher","Zorju contributors");k.SetValue("InstallLocation",home);
            k.SetValue("DisplayIcon",Target(home));
            k.SetValue("UninstallString","\""+Path.Combine(home,"app","Remove.exe")+"\"");
            k.SetValue("NoModify",1);k.SetValue("NoRepair",1);
        }
    }
    static void CheckClosed(string home){
        foreach(var p in Process.GetProcessesByName("Zorju")){
            using(p){
                string file;
                try{file=p.MainModule.FileName;}catch{continue;}
                if(String.Equals(file,Target(home),StringComparison.OrdinalIgnoreCase))
                    throw new IOException("ปิด Zorju Community ก่อน แล้วลองอีกครั้ง");
            }
        }
    }
    internal static void Remove(string home,bool test){
        Guard(home);CheckClosed(home);
        string app=Path.Combine(home,"app");Guard(app);
        Clear(app);
        if(!test)Link(home,true);
        if(Directory.Exists(home)&&!Directory.EnumerateFileSystemEntries(home).Any())Directory.Delete(home);
    }
    internal static void Apply(string home,bool test,Action<int,string> report){
        ServicePointManager.SecurityProtocol=SecurityProtocolType.Tls12;
        CheckClosed(home);Guard(home);
        Directory.CreateDirectory(home);
        if(new DriveInfo(Path.GetPathRoot(home)).AvailableFreeSpace<2000000000L)throw new IOException("ต้องมีพื้นที่ว่างอย่างน้อย 2 GB");
        var stage=Path.Combine(home,Guid.NewGuid().ToString("N"));
        var app=Path.Combine(home,"app");
        var prev=stage+".previous";
        Guard(app);
        if(Directory.Exists(app)&&!File.Exists(Path.Combine(app,"Remove.exe")))throw new IOException("พบโฟลเดอร์อื่นในตำแหน่งที่จะติดตั้ง");
        Directory.CreateDirectory(stage);
        try{
            var asm=Assembly.GetExecutingAssembly();
            int step=0;
            using(var manifest=new StreamReader(asm.GetManifestResourceStream("hashes"))){
                foreach(string name in Assets){
                    report(5+step++*3,"กำลังจัดโต๊ะและเตรียมโปรแกรม");
                    var file=Path.Combine(stage,name);
                    using(var src=asm.GetManifestResourceStream(name))
                    using(var dest=new FileStream(file,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None))
                    using(var hash=SHA256.Create()){
                        src.CopyTo(dest);dest.Position=0;
                        var digest=BitConverter.ToString(hash.ComputeHash(dest)).Replace("-","");
                        if(digest!=manifest.ReadLine())throw new IOException("ไฟล์ติดตั้งไม่สมบูรณ์ กรุณาดาวน์โหลดอีกครั้ง");
                    }
                }
            }
            if(!WebView()){
                if(test)throw new IOException("WebView2 required for smoke test");
                report(30,"กำลังติดตั้ง Microsoft WebView2");EnsureWebView(stage);
            }
            report(34,"ดาวน์โหลดระบบเสียงสำหรับสั่งงาน");
            var folder=Path.Combine(stage,"models");Directory.CreateDirectory(folder);
            var old=Path.Combine(app,"models");Guard(old);
            foreach(var name in Models){
                var path=Path.Combine(old,name);
                if(File.Exists(path)&&(File.GetAttributes(path)&FileAttributes.ReparsePoint)==0)File.Copy(path,Path.Combine(folder,name));
            }
            int count=0;
            if(Run(Path.Combine(stage,"OfficeRuntime.exe"),"--prepare-speech",stage,line=>{
                if(line.StartsWith("Checking "))report(36+count++*11,"เตรียมไฟล์เสียงในเครื่อง  "+count+" / 5");
                if(line.StartsWith("Downloading "))report(54,"ดาวน์โหลดชุดรู้จำเสียงหลายภาษา");
            },2400)!=0)throw new IOException("เตรียมไฟล์เสียงไม่ได้ ตรวจอินเทอร์เน็ตและพื้นที่ว่างแล้วลองอีกครั้ง");
            report(94,"กำลังตรวจไฟล์และสร้างทางลัด");
            CheckClosed(home);
            bool upgrade=Directory.Exists(app);
            if(upgrade)Directory.Move(app,prev);
            try{
                Directory.Move(stage,app);
                if(!test)Link(home,false);
            }catch{
                if(Directory.Exists(app))Directory.Move(app,stage);
                if(upgrade)Directory.Move(prev,app);
                if(!test)Link(home,!upgrade);
                throw;
            }
            if(upgrade)Clear(prev);
        }finally{Clear(stage);}
    }
}
