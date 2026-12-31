// One invocation for one validated console executable. Never run it as the parent user.
// Inherited handles are limited to three anonymous pipes. All other handles are private.
using System;
using System.Text.RegularExpressions;
using System.IO;
using System.IO.Compression;
using System.Text;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Security.Cryptography;
using System.Runtime.InteropServices;
using System.Threading;
using Microsoft.Win32.SafeHandles;

internal static class PortableHost {
    const int MaxOut=1048576;
    const string Kernel="kernel32.dll";
    [StructLayout(LayoutKind.Sequential)]
    struct Handles { public int Length; public IntPtr Descriptor; public int Inherit; }
    [StructLayout(LayoutKind.Sequential)]
    struct Startup {
        public int Size; public IntPtr Reserved, Desktop, Title;
        public uint X,Y,Width,Height,XCount,YCount,Fill,Flags;
        public ushort Show,Len; public IntPtr Pointer,Input,Output,Error,List;
    }
    [StructLayout(LayoutKind.Sequential)]
    struct ProcessInfo { public IntPtr Process,Thread; public uint Pid,Tid; }
    [StructLayout(LayoutKind.Sequential)]
    struct SecurityCaps { public IntPtr Sid, Capabilities; public uint Count, Reserved; }
    [StructLayout(LayoutKind.Sequential)]
    struct Limit {
        public long ProcessTime, JobTime;
        public uint Flags;
        public UIntPtr MinWorking,MaxWorking;
        public uint MaxProcesses;
        public UIntPtr Affinity;
        public uint Priority,Schedule;
        public ulong R,W,O,RB,WB,OB;
        public UIntPtr ProcessMemory,JobMemory,PeakProcessMemory,PeakJobMemory;
    }
    [DllImport("userenv.dll", CharSet=CharSet.Unicode,ExactSpelling=true)]
    static extern int CreateAppContainerProfile(string name,string label,string desc,IntPtr capabilities,uint count,out IntPtr sid);
    [DllImport("userenv.dll", CharSet=CharSet.Unicode,ExactSpelling=true)]
    static extern int DeleteAppContainerProfile(string name);
    [DllImport("advapi32.dll")] static extern IntPtr FreeSid(IntPtr sid);
    [DllImport("advapi32.dll",SetLastError=true)]
    static extern bool OpenProcessToken(IntPtr proc,uint access,out IntPtr token);
    [DllImport("advapi32.dll",SetLastError=true)]
    static extern bool GetTokenInformation(IntPtr token,int info,out int value,int size,out int actual);
    [DllImport(Kernel,SetLastError=true, CharSet=CharSet.Unicode)]
    static extern IntPtr CreateJobObject(IntPtr sa,string name);
    [DllImport(Kernel,SetLastError=true)]
    static extern bool SetInformationJobObject(IntPtr job,int kind,ref Limit limits,int size);
    [DllImport(Kernel,SetLastError=true,EntryPoint="SetInformationJobObject")]
    static extern bool RestrictUserInterface(IntPtr job,int kind,ref uint flags,int size);
    [DllImport(Kernel,SetLastError=true)] static extern bool AssignProcessToJobObject(IntPtr job,IntPtr proc);
    [DllImport(Kernel,SetLastError=true)] static extern bool TerminateJobObject(IntPtr job,uint code);
    [DllImport(Kernel,SetLastError=true)] static extern bool CreatePipe(out IntPtr r,out IntPtr w,ref Handles sa,uint n);
    [DllImport(Kernel,SetLastError=true)] static extern bool SetHandleInformation(IntPtr h,uint mask,uint flags);
    [DllImport(Kernel,SetLastError=true)] static extern bool CloseHandle(IntPtr h);
    [DllImport(Kernel,SetLastError=true)] static extern bool InitializeProcThreadAttributeList(IntPtr list,int count,int flags,ref IntPtr bytes);
    [DllImport(Kernel,SetLastError=true)] static extern bool UpdateProcThreadAttribute(IntPtr list,int flags,IntPtr key,IntPtr value,IntPtr size,IntPtr old,IntPtr bytes);
    [DllImport(Kernel)] static extern void DeleteProcThreadAttributeList(IntPtr list);
    [DllImport(Kernel,SetLastError=true,CharSet=CharSet.Unicode)]
    static extern bool CreateProcess(string app,StringBuilder command,IntPtr psa,IntPtr tsa,bool inherit,uint flags,IntPtr env,string cwd,ref Startup s,out ProcessInfo proc);
    [DllImport(Kernel,SetLastError=true)] static extern bool TerminateProcess(IntPtr proc,uint result);
    [DllImport(Kernel,SetLastError=true)] static extern uint ResumeThread(IntPtr thread);
    [DllImport(Kernel,SetLastError=true)] static extern uint WaitForSingleObject(IntPtr h,uint ms);
    [DllImport(Kernel,SetLastError=true)] static extern bool GetExitCodeProcess(IntPtr proc,out uint code);
    static void Need(bool ok,string step) {
        if(!ok)throw new InvalidOperationException(step+" "+Marshal.GetLastWin32Error());
    }
    static void Close(ref IntPtr h) {
        if(h!=IntPtr.Zero) {CloseHandle(h); h=IntPtr.Zero;}
    }
    static Thread Background(ThreadStart f) {
        Thread t=new Thread(f); t.IsBackground=true; t.Start(); return t;
    }
    static FileStream StreamOf(ref IntPtr handle,FileAccess access) {
        var stream=new FileStream(new SafeFileHandle(handle,true),access,4096,false);
        handle=IntPtr.Zero;return stream;
    }
    static byte[] ReadBounded(Stream stream,int limit) {
        var block=new byte[8192];
        using(var data=new MemoryStream()) {
            int n;
            while((n=stream.Read(block,0,block.Length))!=0) {
                if(data.Length+n>limit) throw new IOException("stream limit");
                data.Write(block,0,n);
            }
            return data.ToArray();
        }
    }
    static string Hash(FileStream f) {
        using(var h=SHA256.Create())return BitConverter.ToString(h.ComputeHash(f)).Replace("-","").ToLowerInvariant();
    }
    // The source, stdin and the verified interpreter's dependency fingerprints have separate lengths.
    // Never put source in the command line or expose the installation directory to a program.
    static byte[] Script(byte[] data,string folder,string program,string script,System.Collections.Generic.List<string> copies,System.Collections.Generic.HashSet<string> dirs) {
        if(data.Length<8)throw new InvalidOperationException("header");
        int metadata=BitConverter.ToInt32(data,0),code=BitConverter.ToInt32(data,4);
        if(metadata<0 || metadata>32768 || code<1 || code>120000 || 8+metadata+code>data.Length)
            throw new InvalidOperationException("length");
        string[] parts=Encoding.ASCII.GetString(data,8,metadata).Split(new char[]{'\n'},StringSplitOptions.RemoveEmptyEntries);
        if(parts.Length>160)throw new InvalidOperationException("dependencies");
        long total=0;
        foreach(string row in parts){
            Match match=Regex.Match(row,@"\A([a-f0-9]{64}) ((?:[a-zA-Z0-9_+-]{1,60}_dlls/)?[a-zA-Z0-9_+-][a-zA-Z0-9._+-]{0,110}\.(?:[dD][lL][lL]|manifest))\z");
            if(!match.Success)throw new InvalidOperationException("module");
            string name=match.Groups[2].Value,source=Path.Combine(Path.GetDirectoryName(program),name),dest=Path.Combine(folder,name);
            if(name.Contains("/")){
                string parent=Path.GetDirectoryName(dest);
                if((File.GetAttributes(Path.GetDirectoryName(source))&FileAttributes.ReparsePoint)!=0)throw new InvalidOperationException("link");
                if(dirs.Add(parent))Directory.CreateDirectory(parent);
            }
            if((File.GetAttributes(source)&FileAttributes.ReparsePoint)!=0)throw new InvalidOperationException("link");
            using(var f=File.OpenRead(source))
            using(var g=new FileStream(dest,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None)){
                copies.Add(dest);
                total+=f.Length;
                if(total>268435456 || f.Length<256)throw new InvalidOperationException("size");
                f.CopyTo(g);g.Flush();g.Position=0;
                if(Hash(g)!=match.Groups[1].Value)throw new InvalidOperationException("module hash");
            }
        }
        using(var f=new FileStream(script,FileMode.CreateNew,FileAccess.Write,FileShare.None))f.Write(data,8+metadata,code);
        var rest=new byte[data.Length-8-metadata-code];
        Buffer.BlockCopy(data,8+metadata+code,rest,0,rest.Length);
        return rest;
    }
    static string Diagnostic(byte[] errors) {
        // Send a fixed category and line number to the author. Never pass through raw program diagnostics.
        var text=errors==null ? "" : Encoding.UTF8.GetString(errors);
        if(Regex.IsMatch(text,@"\Acompile (?:CS|BC)[0-9]{4,5} [0-9]{1,6}\s*\z"))return text.Trim();
        var line=Regex.Match(text,@"\bprogram\.[A-Za-z0-9_+-]{1,12}(?::| on line )(\d{1,6})\b");
        string issue=Regex.IsMatch(text,@"(?i)syntax\s?error|parse\s?error|unexpected token|unexpected constant|invalid.typescript")?"syntax":
            Regex.IsMatch(text,@"(?i)loaderror|cannot find module|module_not_found|cannot load|failed opening")?"dependency":
            Regex.IsMatch(text,@"(?i)permission denied|not permitted|access denied|EACCES|EPERM")?"access":
            Regex.IsMatch(text,@"(?i)NoMethodError|NameError|ReferenceError|undefined method|is not defined")?"symbol":
            Regex.IsMatch(text,@"(?i)typeerror|argumenterror|illegal argument")?"types":"failure";
        return "script "+issue+" "+(line.Success?line.Groups[1].Value:"0");
    }
    static void RemoveScratch(string path) {
        var info=new DirectoryInfo(path);
        if(!info.Name.StartsWith("Zorju-") || info.Parent.FullName.TrimEnd('\\')!=Path.GetTempPath().TrimEnd('\\'))
            throw new InvalidOperationException("scratch");
        Clear(info);
    }
    static void Clear(DirectoryInfo dir) {
        if((dir.Attributes&FileAttributes.ReparsePoint)==0) {
            foreach(var item in dir.GetFileSystemInfos()){
                var sub=item as DirectoryInfo;
                if(sub!=null)Clear(sub);else item.Delete();
            }
        }
        dir.Delete(false);
    }
    static byte[] BuildResult(string dir,bool java) {
        var path=Path.Combine(dir,java?"Main.class":"app.exe");
        if((File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0)throw new InvalidOperationException("link");
        if(!java)using(var file=File.OpenRead(path))return ReadBounded(file,16777216);
        using(var buffer=new MemoryStream()){
            long total=0;
            using(var zip=new ZipArchive(buffer,ZipArchiveMode.Create,true)){
                foreach(string file in Directory.GetFiles(dir,"*.class")){
                    var meta=new FileInfo(file);
                    if((meta.Attributes&FileAttributes.ReparsePoint)!=0||(total+=meta.Length)>4000000)throw new InvalidOperationException("classes");
                    using(var w=zip.CreateEntry(meta.Name).Open())
                    using(var r=meta.OpenRead())r.CopyTo(w);
                }
            }
            return buffer.ToArray();
        }
    }
    static void Run(string[] args,byte[] input) {
        if (args.Length<3 || args.Length>32)throw new InvalidOperationException("arguments");
        var directory=Path.Combine(Path.GetTempPath(),"Zorju-"+Guid.NewGuid().ToString("N"));
        var path=Path.Combine(directory,"tool.exe");
        bool build=Regex.IsMatch(args[2],@"\Anative-build-[a-z][a-z0-9+]{0,10}\z");
        bool launch=args[2]=="native-java";
        bool probe=args[2]=="native-guide";
        bool native=build||launch||probe;
        if(native)path=Path.GetFullPath(args[0]);
        string copy=null;
        var modules=new System.Collections.Generic.List<string>();
        var moduleDirs=new System.Collections.Generic.HashSet<string>(StringComparer.OrdinalIgnoreCase);
        bool script=Regex.IsMatch(args[2],@"\Ascript-[a-z0-9][a-z0-9_+-]{0,11}\z");
        if(native){}
        else if(script)copy=Path.Combine(directory,"program."+args[2].Substring(7));
        else if(args[2]!="stream"){
            if(!Regex.IsMatch(args[2],"^(?:py|js|ts|lua|sql|cs|c|cpp|h|go|rs|java|html|css|rb|php)$"))
                throw new InvalidOperationException("format");
            copy=Path.Combine(directory,"sample."+args[2]);
        }
        var command=new StringBuilder("\""+path+"\"");
        for(int i=3;i<args.Length;i++) {
            if((!native && args[i].Contains(@"\")) || args[i].Length>(native?500:100) || args[i].IndexOfAny(new char[]{'"','\r','\n','\0'})>=0)
                throw new InvalidOperationException("argument");
            command.Append(" \"").Append(args[i]).Append("\"");
        }
        IntPtr zero=IntPtr.Zero;
        IntPtr sid=zero,caps=zero,handles=zero,env=zero,job=zero,token=zero;
        IntPtr reader=zero,writer=zero,errors=zero;
        bool initialized=false,created=false,profile=false;
        string app="Zorju.Worker."+Guid.NewGuid().ToString("N");
        var s=new Startup {Size=Marshal.SizeOf(typeof(Startup)), Flags=0x101};
        var proc=new ProcessInfo();
        try {
            Marshal.ThrowExceptionForHR(CreateAppContainerProfile(app,app,"Zorju limited worker",zero,0,out sid));
            profile=true;
            var acl=new DirectorySecurity();
            acl.SetAccessRuleProtection(true,false);
            var children=InheritanceFlags.ContainerInherit|InheritanceFlags.ObjectInherit;
            acl.AddAccessRule(new FileSystemAccessRule(WindowsIdentity.GetCurrent().User,FileSystemRights.FullControl,
                children,PropagationFlags.None,AccessControlType.Allow));
            acl.AddAccessRule(new FileSystemAccessRule(new SecurityIdentifier(sid),native?FileSystemRights.Modify:FileSystemRights.ReadAndExecute,
                children,PropagationFlags.None,AccessControlType.Allow));
            if(Directory.Exists(directory))throw new InvalidOperationException("collision");
            Directory.CreateDirectory(directory,acl);created=true;
            if(native){
                using(var file=File.OpenRead(path))if(Hash(file)!=args[1])throw new InvalidOperationException("SDK hash");
                if(build){
                    string ext=args[2].Substring("native-build-".Length);
                    if(input.Length>120000)throw new InvalidOperationException("source");
                    File.WriteAllBytes(Path.Combine(directory,"Main."+ext),input);
                    input=new byte[0];
                }
                if(launch){
                    int len=BitConverter.ToInt32(input,0);
                    if(len<1||len>4000000||len+4>input.Length)throw new InvalidOperationException("jar");
                    using(var f=File.Create(Path.Combine(directory,"app.jar")))f.Write(input,4,len);
                    var rest=new byte[input.Length-4-len];
                    Buffer.BlockCopy(input,4+len,rest,0,rest.Length);input=rest;
                }
            }else using(var src=File.OpenRead(args[0]))
            using(var dest=new FileStream(path,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None)) {
                if (src.Length>(script?268435456:67108864) || src.Length<256)throw new InvalidOperationException("size");
                src.CopyTo(dest);dest.Flush();dest.Position=0;
                if (Hash(dest)!=args[1])throw new InvalidOperationException("hash");
            }
            if(script) {
                input=Script(input,directory,args[0],copy,modules,moduleDirs);
                // Ruby resolves the script's ancestors before loading it. The container cannot read those.
                // Use a fixed loader to read only the relative, read-only source in this private directory.
                if (args[2]=="script-rb" && String.Equals(Path.GetFileName(args[0]),"ruby.exe",StringComparison.OrdinalIgnoreCase))
                    command.Append(" -e \"STDIN.binmode.set_encoding('UTF-8');STDOUT.binmode;eval(File.binread('program.rb').force_encoding('UTF-8'),TOPLEVEL_BINDING,'program.rb')\"");
                else command.Append(" program.").Append(args[2].Substring(7));
            } else if(copy!=null) {
                using(var f=new FileStream(copy,FileMode.CreateNew,FileAccess.Write,FileShare.None))f.Write(input,0,input.Length);
                input=new byte[0];
                command.Append(" sample.").Append(args[2]);
            }
            job=CreateJobObject(zero,null);
            Need(job!=zero,"job");
            var limit=new Limit{ Flags=0x2000|0x400|0x200|8|2, ProcessTime=60000000,
                MaxProcesses=1,JobMemory=new UIntPtr(536870912U)};
            if(native){limit.MaxProcesses=build?32U:1U;limit.ProcessTime=build?600000000:120000000;limit.JobMemory=new UIntPtr(1610612736U);}
            Need(SetInformationJobObject(job,9,ref limit,Marshal.SizeOf(limit)),"limits");
            uint ui=255;
            Need(RestrictUserInterface(job,4,ref ui,4),"ui");
            var sa=new Handles{Length=Marshal.SizeOf(typeof(Handles)),Inherit=1};
            Need(CreatePipe(out s.Input,out writer,ref sa,0),"stdin");
            Need(CreatePipe(out reader,out s.Output,ref sa,0),"stdout");
            Need(CreatePipe(out errors,out s.Error,ref sa,0),"stderr");
            foreach(var h in new IntPtr[]{reader,writer,errors})Need(SetHandleInformation(h,1,0),"noinherit");
            IntPtr size=zero;
            InitializeProcThreadAttributeList(zero,2,0,ref size);
            s.List=Marshal.AllocHGlobal(size);
            Need(InitializeProcThreadAttributeList(s.List,2,0,ref size),"list");initialized=true;
            var security=new SecurityCaps{Sid=sid};
            caps=Marshal.AllocHGlobal(Marshal.SizeOf(security));
            Marshal.StructureToPtr(security,caps,false);
            Need(UpdateProcThreadAttribute(s.List,0,new IntPtr(0x20009),caps,new IntPtr(Marshal.SizeOf(security)),zero,zero),"capabilities");
            handles=Marshal.AllocHGlobal(3*IntPtr.Size);
            Marshal.Copy(new IntPtr[]{s.Input,s.Output,s.Error},0,handles,3);
            Need(UpdateProcThreadAttribute(s.List,0,new IntPtr(0x20002),handles,new IntPtr(3*IntPtr.Size),zero,zero),"handles");
            string win=Environment.GetFolderPath(Environment.SpecialFolder.Windows);
            // A utility may derive its config or history path from a home variable.
            // Keep every one pointed at this run's read-only scratch directory.
            if(native){
                Directory.CreateDirectory(Path.Combine(directory,"Packages",app,"AC","Temp"));
                string bin=Path.GetDirectoryName(path);
                env=Marshal.StringToHGlobalUni("APPDATA="+directory+"\0CGO_ENABLED=0\0GOCACHE="+directory+"\\cache\0GOMAXPROCS=2\0GOPROXY=off\0GOTMPDIR="+directory+"\0GOTOOLCHAIN=local"+
                    "\0HOME="+directory+"\0LOCALAPPDATA="+directory+"\0PATH="+bin+";"+win+"\\System32\0SystemRoot="+win+
                    "\0TEMP="+directory+"\0TMP="+directory+"\0USERPROFILE="+directory+"\0WINDIR="+win+"\0\0");
            }else env=Marshal.StringToHGlobalUni("APPDATA="+directory+"\0HOME="+directory+
                "\0LOCALAPPDATA="+directory+"\0NO_COLOR=1\0SystemRoot="+win+
                "\0TEMP="+directory+"\0TMP="+directory+"\0USERPROFILE="+directory+"\0WINDIR="+win+"\0\0");
            // Extended startup, hidden console, Unicode environment, suspend until all checks pass.
            Need(CreateProcess(path,command,zero,zero,true,0x80000|0x8000000|0x400|4,env,directory,ref s,out proc),"process");
            Close(ref s.Input);Close(ref s.Output);Close(ref s.Error);
            Need(AssignProcessToJobObject(job,proc.Process),"assign");
            Need(OpenProcessToken(proc.Process,8,out token),"token");
            int value,length;
            Need(GetTokenInformation(token,29,out value,4,out length) && value==1,"container");
            byte[] output=null,report=null;
            using (var sink=StreamOf(ref writer,FileAccess.Write))
            using (var source=StreamOf(ref reader,FileAccess.Read))
            using (var noise=StreamOf(ref errors,FileAccess.Read)) {
                int failed=0;
                Thread stdout=Background(delegate{
                    try {output=ReadBounded(source,MaxOut);}
                    catch(IOException){Interlocked.Exchange(ref failed,1);TerminateJobObject(job,1);}
                });
                Thread stderr=Background(delegate {
                    try {report=ReadBounded(noise,131072);}
                    catch(IOException){Interlocked.Exchange(ref failed,1);TerminateJobObject(job,1);}
                });
                Thread stdin=Background(delegate {
                    try {using(sink){sink.Write(input,0,input.Length);}}
                    catch(IOException){Interlocked.Exchange(ref failed,1);}
                });
                try {
                    Need(ResumeThread(proc.Thread)!=0xffffffff,"resume");
                    if (WaitForSingleObject(proc.Process,build?85000U:12000U)!=0)throw new InvalidOperationException("deadline");
                } finally {
                    TerminateJobObject(job,1);
                    WaitForSingleObject(proc.Process,2000);
                    if(!stdin.Join(1000)||!stdout.Join(1000)||!stderr.Join(1000))throw new InvalidOperationException("pipes");
                }
                uint code;
                Need(GetExitCodeProcess(proc.Process,out code),"exit");
                if(native && code!=0 && report!=null)Console.Error.Write(Encoding.UTF8.GetString(report).Replace(directory,"[work]").Substring(0,Math.Min(1200,Encoding.UTF8.GetString(report).Replace(directory,"[work]").Length)));
                if(code!=0)throw new InvalidOperationException(script?Diagnostic(report):"exit "+code.ToString("x"));
                if(failed!=0||output==null)throw new InvalidOperationException("stream");
                if(build)output=BuildResult(directory,args[2]=="native-build-java");
                Console.OpenStandardOutput().Write(output,0,output.Length);
            }
        } finally {
            if (proc.Process!=zero) {
                if(WaitForSingleObject(proc.Process,0)!=0) {
                    TerminateProcess(proc.Process,1);WaitForSingleObject(proc.Process,2000);
                }
                Close(ref proc.Process);
            }
            Close(ref proc.Thread); Close(ref token); Close(ref job);
            Close(ref s.Input);Close(ref s.Output);Close(ref s.Error);
            Close(ref reader);Close(ref writer);Close(ref errors);
            if(initialized)DeleteProcThreadAttributeList(s.List);
            foreach(var address in new IntPtr[]{s.List,caps,handles,env})if(address!=zero)Marshal.FreeHGlobal(address);
            if(sid!=zero)FreeSid(sid);
            if(profile)DeleteAppContainerProfile(app);
            if(created && native)RemoveScratch(directory);
            else if(created) {
                foreach(string file in modules)File.Delete(file);
                foreach(string sub in moduleDirs)Directory.Delete(sub,false);
                if(copy!=null&&File.Exists(copy))File.Delete(copy);
                if(File.Exists(path))File.Delete(path);
                Directory.Delete(directory,false);
            }
        }
    }
    static int Main(string[] args) {
        try {
            Run(args,ReadBounded(Console.OpenStandardInput(),args.Length>2&&args[2]=="native-java"?6000000:MaxOut));
            return 0;
        } catch(InvalidOperationException e) {
            Console.Error.WriteLine(e.Message);return 1;
        } catch(Exception e) {
            Console.Error.WriteLine(e.GetType().Name);return 2;
        }
    }
}
