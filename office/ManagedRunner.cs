// The worker assembly and libraries must never be loaded by the desktop or the Python process.
using System;
using System.IO;
using System.Reflection;
using System.Text;
class ManagedRunner {
    static int Main(string[] args) {
        try{
            if(args.Length!=1 || args[0]!="program.clr")return 2;
            Console.SetIn(new StreamReader(Console.OpenStandardInput(),new UTF8Encoding(false)));
            Console.SetOut(new StreamWriter(Console.OpenStandardOutput(),new UTF8Encoding(false)){AutoFlush=true});
            MethodInfo main=Assembly.Load(File.ReadAllBytes("program.clr")).EntryPoint;
            object result=main.Invoke(null,main.GetParameters().Length==0?null:new object[]{new string[0]});
            Console.Out.Flush();
            return result is int?(int)result:0;
        }catch(Exception){return 1;}
    }
}
