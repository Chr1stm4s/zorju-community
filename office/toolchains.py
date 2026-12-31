"""Host-native compilers, shared only via verified bindings. No service dependency."""
import hashlib,json,re,subprocess,tempfile,threading,os,struct,zipfile,tarfile
from pathlib import Path
from collections import OrderedDict
import projects,lab,winrepo as repo,work,windows_sdk as sdk,capsule,free_catalog
ORIGINS=('windows-sdk','alpine')
PKG=r'[a-z0-9][a-z0-9+_.-]{0,55}'
HEX=r'[0-9a-f]{64}'
LOCK=threading.RLock()
CACHE=OrderedDict()
ALIASES={'c++':'cpp','cxx':'cpp','g++':'cpp','rustc':'rust','javac':'java'}
TITLES={'cpp':'C++','rust':'Rust','java':'Java'}
BUILTIN={
 'cpp':dict(packages=['winlibs'],compiler='g++',extension='cpp',args=['-static','-std=c++20','{source}','-o','{out}']),
 'rust':dict(packages=['rust'],compiler='rustc',extension='rs',args=['--edition=2021','{source}','-o','{out}']),
 'java':dict(packages=['jdk'],compiler='javac',extension='java',args=['-encoding','UTF-8','-proc:none','{source}'])}
ECHO={'cpp':'#include <iostream>\nint main(){std::cout << std::cin.rdbuf();}',
'rust':'use std::io::{self, Read}; fn main(){let mut s=String::new();io::stdin().read_to_string(&mut s).unwrap();print!("{}",s);}',
'java':'public class Main { public static void main(String[] args) throws Exception {System.out.write(System.in.readAllBytes()); System.out.flush();} }'}
HINTS={'cpp':'C++20, main(), cin and cout, standard headers.','rust':'Rust edition 2021. fn main(), std::io::Read, print! not println!, no crates.',
'java':'Java 21. public class Main, public static void main(String[] args) throws Exception, UTF-8, System.out.print. No package declaration.'}
EXTRA="""For C++ (cpp), Rust and Java, use complete console source. For another compiled language provide a toolchain under runtime, using "runtime":{"compiler":"compilername","packages":["package"],"extension":"ext","args":["{source}","-o","{out}"]} with the real compiler's correct argument order and required subcommand. Use one free Windows x64 SDK from Scoop Main (ZIP archive), its package ID, compiler basename and argument tokens only. {source} and {out} are required placeholders. Produce one native Windows executable. No shell, scripts, URLs, plugins or paths. Optional top-level "libraries" list of Windows header-only C++ packages (e.g. fmt) and "link" list of simple library names for -l. No external dependencies unless necessary. Read UTF-8 stdin and write only the answer to stdout without a newline."""
def digest(o):return hashlib.sha256(json.dumps(o,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def valid(s,p=PKG):return isinstance(s,str) and re.fullmatch(p,s) is not None
def spec(lang,proposal,libs=None,link=None):
    d=BUILTIN.get(lang,proposal)
    if not isinstance(d,dict) or set(d)!={'compiler','packages','extension','args'}:raise lab.Invalid('ต้องระบุชุดคอมไพเลอร์และรูปแบบผลลัพธ์')
    p,c,e,a=d['packages'],d['compiler'],d['extension'],d['args']
    libs=[] if libs is None else libs
    link=[] if link is None else link
    if (not isinstance(p,list) or not 1<=len(p)<=5 or not isinstance(libs,list) or len(libs)>5
        or not all(valid(n) for n in p+libs) or not valid(c,r'[a-z][a-z0-9_+.-]{0,39}') or not valid(e,r'[a-z][a-z0-9+]{0,10}')
        or c in {'sh','ash','bash','env','busybox','apk','make','cmake','sudo','curl','wget','docker','python','perl','node','xargs'}
        or not isinstance(a,list) or not 1<=len(a)<=14 or a.count('{source}')!=1
        or lang!='java' and a.count('{out}')!=1
        or not all(isinstance(t,str) and (t in ('{source}','{out}','-proc:none') or valid(t,r'[-a-zA-Z0-9][a-zA-Z0-9_+.=-]{0,47}')) for t in a)
        or not isinstance(link,list) or len(link)>5 or any(not valid(t,r'[a-zA-Z][a-zA-Z0-9_+.-]{0,41}') for t in link)):
        raise lab.Invalid('ตรวจชื่อแพ็กเกจหรือตัวเลือกคอมไพเลอร์ไม่ผ่าน')
    return dict(d,libraries=libs,link=link)

def invoke(path,sha,mode,args,data=b''):
    if not projects.safe(path) or repo.filehash(path)!=sha:raise repo.Ineligible('ไฟล์คอมไพเลอร์เปลี่ยนไป')
    env={k:v for k,v in os.environ.items() if k.upper() in
        {'SYSTEMROOT','TEMP','TMP','WINDIR','SYSTEMDRIVE','USERPROFILE','LOCALAPPDATA','APPDATA'}}
    try:
        run=subprocess.run([str(capsule.host()),str(path),sha,mode,*args],input=data,
                           timeout=100,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,env=env)
    except (OSError,subprocess.SubprocessError) as e:raise lab.Invalid('เปิดชุดภาษา Windows ไม่สำเร็จ') from e
    if run.returncode:
        detail=run.stderr.decode('utf8','replace').replace(str(path.parent),'[compiler]')
        raise lab.Invalid('คอมไพล์หรือรันบน Windows ไม่ผ่าน · '+detail[:630])
    return run.stdout

def driver(recipe,path,sha,guard):
    """Use help text from a sandboxed SDK, never evaluate flags from its output."""
    args=recipe['args']
    if not all(t in ('{source}','{out}','build','compile','-o','--output') for t in args):return recipe
    def help_text(*topic):
        guard()
        return invoke(path,sha,'native-guide',list(topic)).decode('utf8','replace')[:65536]
    try:
        text=help_text('help')
        for command in ('build','compile'):
            if not re.search(r'(?im)^\s*'+command+r'\s+.*(?:compil|build|executable)',text):continue
            hdr=re.search(r'(?i)usage:\s*'+re.escape(recipe['compiler'])+r'(?:\.exe)?\s+'+command+r'\s+([^\n]+)',help_text('help',command))
            if hdr and re.search(r'(?:^|\[|\s)-o\s+(?:output|file|path|name)',hdr[1],re.I):
                return dict(recipe,args=[command,'-o','{out}','{source}'])
    except lab.Invalid:pass
    return recipe

def prepare(o,lang,proposal,libs,link,check,guard,report):
    if lang not in BUILTIN and isinstance(proposal,dict) and isinstance(proposal.get('compiler'),str):
        proposal=dict(proposal,compiler=proposal['compiler'].lower().removesuffix('.exe'))
    r=spec(lang,proposal,libs,link)
    denied={'cmd','powershell','pwsh','wscript','mshta','rundll32','reg','regsvr32','cscript'}
    if lang not in BUILTIN and (len(r['packages'])!=1 or r['compiler'] in denied or not valid(r['compiler'],r'[a-z][a-z0-9_+-]{0,39}')):
        raise lab.Invalid('ระบุคอมไพเลอร์ Windows หนึ่งชุดและชื่อแพ็กเกจหลักเท่านั้น')
    main=r['packages'][0]
    root,kit=sdk.provision(main,None,guard,report,check)
    try:exe=sdk.find_tool(root,r['compiler'])
    except repo.Ineligible:
        if lang in BUILTIN or lang in denied or not valid(lang,r'[a-z][a-z0-9_+-]{0,39}') or lang!=kit.get('name'):raise
        alternative=dict(proposal,compiler=lang)
        r=spec(lang,alternative,libs,link)
        exe=sdk.find_tool(root,lang)
        report('พบตัวคอมไพล์ชื่อเดียวกับชุดภาษาที่ติดตั้งแล้ว')
    if lang not in BUILTIN and r['extension'] in ('exe','dll','cmd','bat','ps1','msi','com','vbs','js','jar','class'):
        if (lang!=r['compiler'] or not valid(lang,r'[a-z][a-z0-9]{0,9}') or lang==r['extension']
                or not any((root/'src').rglob('*.'+lang))):
            raise lab.Invalid('extension must describe the SOURCE file, never the binary.')
        r=dict(r,extension=lang)
        report('ปรับนามสกุลไฟล์ตามตัวอย่างในชุดภาษาแล้ว')
    sha=repo.filehash(exe)
    if lang not in BUILTIN:
        adjusted=driver(r,exe,sha,guard)
        if adjusted!=r:report('ปรับวิธีคอมไพล์ตามคู่มือบนเครื่องแล้ว')
        r=adjusted
    resources=[]
    for raw in r['libraries']:
        name=raw.removesuffix('-dev')
        if lang!='cpp':raise lab.Invalid('Use the standard library for this compiler')
        path,extra=sdk.provision(name,None,guard,report,check)
        if not (path/'include').is_dir():raise lab.Invalid('ต้องใช้ไลบรารีที่มีส่วนหัวสำหรับ Windows')
        resources.append(extra)
    b=dict(origin='windows-sdk',language=lang,package=r['compiler'],version=kit['version'],extension=r['extension'],
           sha256=sha,recipe=r,sdk=kit,dependencies=resources)
    if lang=='java':b['java']=repo.filehash(sdk.find_tool(root,'java'))
    guard()
    o.set('toolchain/'+digest(b),True)
    return b

def bind(team,who,lang,proposal,libs,link,check):
    def guard():team.o.windows.check(team.guard)
    guard()
    try:
        return prepare(team.o,lang,proposal,libs,link,check,guard,lambda msg:team.report(who,msg))
    except (OSError,TypeError,ValueError,StopIteration,KeyError,zipfile.BadZipFile,tarfile.TarError) as e:
        raise repo.Ineligible('ตรวจชุดคอมไพเลอร์สำหรับ Windows ไม่ผ่าน') from e

def extension(b):
    r=b['recipe']
    if b['origin'] not in ORIGINS or not valid(b['sha256'],HEX) or b['extension']!=r['extension'] or b['package']!=r['compiler']:raise ValueError()
    try:
        expected=spec(b['language'],{k:v for k,v in r.items() if k not in ('libraries','link')},r['libraries'],r['link'])
    except lab.Invalid as exc:raise ValueError() from exc
    if b['origin']=='alpine':
        if b['version']!='3.22' or expected['extension']!=b['extension']:raise ValueError()
    elif r!=expected or b['version']!=b['sdk']['version']:raise ValueError()
    return b['extension']

def effective(code,o,guard,check=False):
    b=code['runtime']
    extension(b)
    o.windows.check(guard)
    if b['language']!=code['language'] or not o.get('toolchain/'+digest(b)):raise repo.Ineligible('หลักฐานชุดภาษาเปลี่ยนไป')
    if b['origin']=='alpine':
        key='windows-upgrade/'+digest(b)
        new=o.get(key)
        if new is None:
            r=b['recipe']
            proposal={k:v for k,v in r.items() if k not in ('link','libraries')}
            new=prepare(o,b['language'],proposal,r['libraries'],r['link'],check,lambda:o.windows.check(guard),lambda m:None)
            o.set(key,new)
        if new['origin']!='windows-sdk' or new['language']!=code['language'] or not o.get('toolchain/'+digest(new)):raise repo.Ineligible('ยืนยันการย้ายชุดภาษาไม่ได้')
        b=new
    return b

def resolve(code,o,guard):
    b=effective(code,o,guard)
    exe=sdk.find_tool(sdk.locate(b['sdk']),b['package'])
    sdk.require(repo.filehash(exe)==b['sha256'])
    return exe,{}

def execute(code,inputs,o,guard):
    b=effective(code,o,guard)
    def check():o.windows.check(guard)
    lang=code['language']
    r=b['recipe'];src=code['source'].encode()
    data=[x.encode() for x in inputs]
    if sum(map(len,data))+len(src)>lab.MAX_BYTES:raise lab.Invalid('ข้อมูลโปรแกรมเกินกำหนด')
    key=(str(o.root),digest(b),hashlib.sha256(src).hexdigest())
    with LOCK:exe=CACHE.get(key)
    root=sdk.locate(b['sdk'])
    if not exe:
        path=sdk.find_tool(root,b['package'])
        if not b['sdk'].get('registered'):sdk.verify(root,sdk.current(b['sdk']['name'])[1])
        name='Main.'+r['extension']
        args=[{'{source}':name,'{out}':'app.exe'}.get(t,t) for t in r['args']]
        for resource in b['dependencies']:
            dep=sdk.locate(resource)
            sdk.verify(dep,sdk.current(resource['name'])[1])
            if resource['name']=='fmt':args.append('-DFMT_HEADER_ONLY')
            args.append('-I'+str(dep/'include'))
        args.extend('-l'+s for s in r['link'] if s!='fmt')
        check()
        exe=invoke(path,b['sha256'],'native-build-'+r['extension'],args,src)
        if not exe.startswith(b'PK\x03\x04' if lang=='java' else b'MZ'):raise lab.Invalid('ไม่พบผลคอมไพล์สำหรับ Windows')
        with LOCK:
            CACHE[key]=exe
            while len(CACHE)>6:CACHE.popitem(last=False)
    out=[];size=0
    with tempfile.TemporaryDirectory(prefix='zorju-bin-') as tmp:
        file=Path(tmp)/'app.exe'
        if lang!='java':file.write_bytes(exe)
        for value in data:
            check()
            try:
                if lang=='java':
                    raw=invoke(sdk.find_tool(root,'java'),b['java'],'native-java',['-XX:-UsePerfData','-Dfile.encoding=UTF-8','-cp','app.jar','Main'],struct.pack('<I',len(exe))+exe+value)
                else:raw=capsule.run(file,hashlib.sha256(exe).hexdigest(),[],value)
                size+=len(raw)
                if size>lab.MAX_BYTES:raise lab.Invalid('ผลลัพธ์เกินกำหนด')
                out.append(raw.decode().replace('\r\n','\n'))
            except (UnicodeError,free_catalog.Unavailable) as e:raise lab.Invalid('รันโปรแกรม Windows ไม่ผ่านในพื้นที่แยก') from e
    check()
    return out
