// Loaded exclusively inside PortableHost. No build scripts, MSBuild, analyzers or file resolvers.
using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Collections.Generic;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.VisualBasic;

class CompilerBridge {
    static int Main(string[] args) {
        AppDomain.CurrentDomain.AssemblyResolve+=delegate(object sender,ResolveEventArgs e) {
            string name=new System.Reflection.AssemblyName(e.Name).Name;
            switch(name) {
                case "System.Runtime.CompilerServices.Unsafe":
                case "System.Memory":
                case "System.Collections.Immutable":
                case "System.Reflection.Metadata":
                case "System.Numerics.Vectors":
                case "System.Buffers":
                    return System.Reflection.Assembly.LoadFrom(name+".dll");
                default:return null;
            }
        };
        return Compile(args);
    }
    [System.Runtime.CompilerServices.MethodImpl(System.Runtime.CompilerServices.MethodImplOptions.NoInlining)]
    static int Compile(string[] args) {
        try {
            var source=File.ReadAllText(args.Last(),Encoding.UTF8);
            var framework=Path.GetDirectoryName(typeof(object).Assembly.Location);
            var paths=new List<string>();
            foreach(string file in new[]{"mscorlib.dll","System.dll","System.Core.dll","System.Xml.dll","System.Data.dll","System.Numerics.dll","System.Runtime.Serialization.dll","System.Xml.Linq.dll","netstandard.dll"})
                if(File.Exists(Path.Combine(framework,file)))paths.Add(Path.Combine(framework,file));
            foreach(string name in args.Take(args.Length-1)) {
                if(Path.GetFileName(name)!=name || !name.EndsWith(".dll"))return 3;
                paths.Add(name);
            }
            var refs=paths.Select(p=>MetadataReference.CreateFromImage(File.ReadAllBytes(p))).ToList();
            Compilation compiler;
            if(args.Last()=="program.cs") {
                compiler=CSharpCompilation.Create("LocalWorker",new[]{CSharpSyntaxTree.ParseText(source)},refs,
                    new CSharpCompilationOptions(OutputKind.ConsoleApplication,deterministic:true,concurrentBuild:false));
            } else if(args.Last()=="program.vb") {
                compiler=VisualBasicCompilation.Create("LocalWorker",new[]{VisualBasicSyntaxTree.ParseText(source)},refs,
                    new VisualBasicCompilationOptions(OutputKind.ConsoleApplication,embedVbCoreRuntime:true,deterministic:true,concurrentBuild:false));
            } else return 3;
            using(var buffer=new MemoryStream()){
                var result=compiler.Emit(buffer);
                if(!result.Success){
                    var d=result.Diagnostics.First(x=>x.Severity==DiagnosticSeverity.Error);
                    Console.Error.WriteLine("compile "+d.Id+" "+(d.Location.GetLineSpan().StartLinePosition.Line+1));
                    return 2;
                }
                if(buffer.Length>120000)return 4;
                buffer.WriteTo(Console.OpenStandardOutput());
            }
            return 0;
        }catch(Exception e){Console.Error.WriteLine(e.GetType().Name);return 1;}
    }
}
