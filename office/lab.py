"""One-shot arithmetic/text workers. No bindings from Python are exported to JS."""
import json
import os
import subprocess
import sys
from pathlib import Path
if __name__=='__main__' and not getattr(sys,'frozen',False):
    sys.path.insert(0,str(Path(__file__).resolve().parent))
import languages

MAX_BYTES=1_048_576
MAX_CODE=24_000

class Invalid(ValueError):pass

def encode(value):
    return json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':'))

def evaluate(source,value):
    """Runs only in the child. No QuickJS std, os, module loader or Python callbacks."""
    import quickjs
    context=quickjs.Context()
    context.set_memory_limit(40*1024*1024)
    context.set_max_stack_size(360*1024)
    context.set_time_limit(.75)
    body='''"use strict";
    (function(){
      const stringify=JSON.stringify, finite=Number.isFinite;
      const input=JSON.parse(%s);
      const main=(function(){
        %s
        return run;
      })();
      const result=main(input);
      if (result && typeof result.then === "function") throw Error("Asynchronous result");
      return stringify(result, function(key,v){
        if(typeof v==="number" && !finite(v))throw Error("Non-finite number");
        if(["undefined","function","symbol","bigint"].includes(typeof v))throw Error("Expected JSON");
        return v;
      });
    })()'''%(json.dumps(encode(value)),source)
    out=context.eval(body)
    if not isinstance(out,str) or len(out.encode('utf8'))>MAX_BYTES:
        raise Invalid("Result exceeds 1 MiB or is not JSON")
    return json.loads(out)

def child():
    # There is no live office, microphone, database or credentials in this process.
    try:
        data=json.loads(sys.stdin.buffer.read(2*MAX_BYTES+1))
        if not 1<=len(data['inputs'])<=16 or len(data['source'])>MAX_CODE:raise Invalid("Size")
        lang=data.get('language','javascript')
        if lang not in languages.NAMES:raise Invalid('ไม่รองรับภาษานี้')
        if lang!='javascript':
            languages.check_structure(data['source'],lang)
            if not all(isinstance(x,str) for x in data['inputs']):raise Invalid('ข้อมูลต้องเป็นข้อความ')
        results=[]
        if lang=='python':results=languages.python_values(data['source'],data['inputs'])
        else:
            evaluator={'javascript':evaluate,'lua':languages.lua_value,'sql':languages.sql_value}[lang]
            for value in data['inputs']:
                results.append(evaluator(data['source'],value))
                if len(encode(results).encode('utf8'))>MAX_BYTES:raise Invalid("Result too large")
        if len(encode(results).encode('utf8'))>MAX_BYTES:raise Invalid("Result too large")
        response=encode(dict(results=results)).encode("utf8")
    except Exception as e:
        response=json.dumps(dict(error=str(e).split('\n')[0][:210] or type(e).__name__)).encode('ascii')
    sys.stdout.buffer.write(response+b'\n')
    sys.stdout.buffer.flush()

def run(source,inputs,language='javascript'):
    if language not in languages.NAMES:raise Invalid('ไม่รองรับภาษานี้')
    if not isinstance(source,str) or not source.strip() or len(source)>MAX_CODE:raise Invalid('ตรวจขนาดโปรแกรมอีกครั้ง')
    if not isinstance(inputs,list) or not 1<=len(inputs)<=16:raise Invalid('จำนวนข้อมูลทดสอบไม่ถูกต้อง')
    try:payload=encode(dict(source=source,inputs=inputs,language=language)).encode("utf8")
    except (ValueError,TypeError,UnicodeError,RecursionError) as e:raise Invalid('อ่านข้อมูลทดสอบไม่ได้') from e
    if len(payload)>MAX_BYTES:raise Invalid('ข้อมูลเกิน 1 เมกะไบต์ ลองแบ่งเป็นส่วนเล็กลง')
    cmd=([sys.executable,'--office-js-child'] if getattr(sys,'frozen',False) else
         [sys.executable,'-I',str(Path(__file__).resolve())])
    env={k:v for k,v in os.environ.items() if k.upper().startswith('_PYI_') or k.upper() in
         {'SYSTEMROOT','TEMP','TMP','WINDIR','SYSTEMDRIVE','COMSPEC','USERPROFILE','LOCALAPPDATA'}}
    try:
        proc=subprocess.run(cmd,input=payload,timeout=13,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),env=env)
        if proc.returncode or len(proc.stdout)>MAX_BYTES+128:raise ValueError()
        report=json.loads(proc.stdout)
    except (ValueError,OSError,subprocess.SubprocessError,RecursionError) as e:
        raise Invalid("หยุดโปรแกรมที่ใช้ทรัพยากรเกินหรือไม่ส่งผลกลับ") from e
    if 'error' in report:raise Invalid(str(report['error'])[:210])
    if not isinstance(report.get('results'),list) or len(report['results'])!=len(inputs):raise Invalid('จำนวนผลทดสอบไม่ครบ')
    return report['results']

if __name__=='__main__':child()
