"""Execute a hash-pinned Windows console binary only inside PortableHost."""
from __future__ import annotations
import os,re,sys,subprocess
from pathlib import Path
import projects,free_catalog as catalog

def host():
    return (Path(sys._MEIPASS)/'isolated/PortableHost.exe' if getattr(sys,'frozen',False)
            else Path(__file__).resolve().parent/'build/PortableHost.exe')

class ScriptError(catalog.Unavailable):pass

def run(file,digest,argv,value=b'',*,copy_as='stream'):
    runner=host()
    if os.name!='nt' or not runner.is_file() or not projects.safe(runner):
        raise catalog.Unavailable('ตัวเปิดโปรแกรมแบบแยกสิทธิ์ของ Windows ยังไม่พร้อม')
    if not projects.safe(file) or not file.is_file() or not re.fullmatch('[0-9a-f]{64}',digest):
        raise catalog.Unavailable('ต้องตรวจโปรแกรมที่ติดตั้งใหม่')
    if (not isinstance(value,bytes) or len(value)>1048576 or len(argv)>12 or
        any(not isinstance(a,str) or len(a)>90 or not re.fullmatch(r'[a-zA-Z0-9_+=.,:-]*',a) for a in argv)):
        raise catalog.Unavailable('ข้อมูลหรือรูปแบบการใช้เครื่องมือนี้เกินขอบเขต')
    env={k:v for k,v in os.environ.items() if k.upper() in
         {'SYSTEMROOT','TEMP','TMP','WINDIR','SYSTEMDRIVE','USERPROFILE','LOCALAPPDATA','APPDATA'}}
    try:
        p=subprocess.run([str(runner),str(file.resolve()),digest,copy_as,*argv],input=value,
           capture_output=True,env=env,creationflags=subprocess.CREATE_NO_WINDOW,timeout=18)
        if p.returncode or len(p.stdout)>1048576:
            reason=p.stderr.decode('ascii','replace').strip()
            if copy_as in ('script-cs','script-vb') and re.fullmatch(r'compile (CS|BC)[0-9]{4,5} [0-9]{1,6}',reason):
                _,code,line=reason.split()
                raise ScriptError('Compiler error '+code+' at line '+line+'. Correct the source and imports.')
            problem=re.fullmatch(r'script (syntax|dependency|access|symbol|types|failure) (\d{1,6})',reason)
            if problem and copy_as.startswith('script-'):
                hint={'syntax':'Syntax error. Check braces, newlines and statement separators.',
                       'dependency':'Dependency unavailable. Use only builtins.',
                       'access':'Access denied. Only stdin and stdout are available.',
                       'symbol':'Unknown name, method or variable. Check runtime API.',
                       'types':'Wrong type or number of arguments.',
                       'failure':'The interpreter exited with an error. Simplify the program.'}[problem[1]]
                raise ScriptError(hint+(' Line '+problem[2] if problem[2]!='0' else ''))
            if reason=='deadline':raise catalog.Unavailable('โปรแกรมทำงานนานเกินไป จึงหยุดการทดลอง')
            raise catalog.Unavailable('โปรแกรมไม่ผ่านการทดสอบในพื้นที่แยก')
        return p.stdout
    except (OSError,subprocess.SubprocessError) as exc:
        raise catalog.Unavailable('ยังเปิดโปรแกรมในพื้นที่แยกของ Windows ไม่ได้') from exc

def probe(file,digest,version,guard):
    marker=version.lstrip('vV')
    for argv in (['--version'],['-V'],['-version']):
        guard()
        try:result=run(file,digest,argv).decode('utf8')
        except (UnicodeError,catalog.Unavailable):continue
        if re.search(r'(?<![a-z0-9.])v?'+re.escape(marker)+r'(?![a-z0-9._+-])',result[:512],re.I):
            return argv
    raise catalog.Incompatible('ตรวจเลขรุ่นจากโปรแกรมที่เปิดไม่ได้ จึงยังไม่ใช้ตัวนี้')
