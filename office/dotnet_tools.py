"""Provision Roslyn and NuGet references per office. Only sandboxed processes see the assemblies."""
from pathlib import Path,PurePosixPath
import base64,hashlib,io,json,os,re,struct,sys,tempfile,threading,zipfile
import capsule,free_catalog,internet,lab,projects,work,winrepo as repo

KIT='microsoft.net.compilers.toolset'
VERSION='4.14.0'
DIGEST='941a9cf3ea618d88d01a3dd6b1a45a06bcf07716a9f81ce4031caa3edd24a845'
ROOT='https://api.nuget.org/v3'
COMPILERS={'csharp':('C#','cs'),'vbnet':('Visual Basic .NET','vb')}
ALIASES={'c#':'csharp','cs':'csharp','c-sharp':'csharp','ซีชาร์ป':'csharp','vb':'vbnet','vb.net':'vbnet','visual basic .net':'vbnet','visual basic':'vbnet','visualbasic':'vbnet','เบสิกดอตเน็ต':'vbnet'}
HINTS={
 'csharp':'Compile C# console program (.NET Framework 4.8). using System; using System.Linq; class Program { static void Main() { string s=Console.In.ReadToEnd(); /* process */ Console.Write(result); } } Use exact case and correct braces. For Newtonsoft.Json object fields, use Newtonsoft.Json.Linq.JObject.Parse(s)["field"] with a null check. Do not use reflection to read JSON keys.',
 'vbnet':'Compile VB.NET console program. Imports System and System.Linq on separate lines. Module Program then Sub Main() then Dim s As String = Console.In.ReadToEnd() then compute and Console.Write(result), End Sub and End Module on separate lines.'}
EXTRA=' Use standard APIs or request up to 3 free .NET Framework libraries via "libraries":["NuGet.PackageId"] in the outer JSON. Never output shell commands. No files or network.'
ECHO={'csharp':'using System; class Program { static void Main(){Console.Write(Console.In.ReadToEnd());}}',
      'vbnet':'Imports System\nModule Program\nSub Main()\nConsole.Write(Console.In.ReadToEnd())\nEnd Sub\nEnd Module'}
_LOCK=threading.RLock()
_ID=r'[a-z0-9]+(?:[._-][a-z0-9]+)*'
_VER=r'[0-9]{1,6}(?:\.[0-9]{1,6}){2,3}'
LIBRARY=r'(?:ไลบรารี่?|ไลบรารี|ไลบรารี้|library|nuget)\s+([A-Za-z][A-Za-z0-9_.-]{0,79})'
LIB_ORDER=re.compile(r'^(?:ช่วย|ลอง|ขอ)?\s*(?:ติดตั้ง|เตรียม|ลง|ตรวจ(?:สอบ)?|เช็ก)\s*'+LIBRARY,re.I)

def namespaces(src):
    # References are package identifiers, never compiler arguments. Framework namespaces need no download.
    result=[]
    for part in re.findall(r'(?im)^\s*(?:using|imports)\s+([a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*)\s*(?:;|$)',src):
        if part.lower().split('.')[0] in ('system','microsoft','my'):continue
        if part.lower().startswith('newtonsoft.json.'):part='Newtonsoft.Json'
        if part not in result:result.append(part)
    return result

def sha(data):return hashlib.sha256(data).hexdigest()

def packages(goal,proposed):
    if not isinstance(proposed,list):raise lab.Invalid('libraries must be a list of NuGet names')
    names=re.findall(LIBRARY,goal,re.I)
    if re.search(r'(?:ห้าม|ไม่(?:ต้อง|ให้)?)\s*(?:ติดตั้ง|ใช้|เพิ่ม)?\s*(?:ไลบรา|library|nuget)',goal,re.I):
        if proposed:raise lab.Invalid('Use the standard library only')
        return []
    if names and any(not isinstance(n,str) or n.lower() not in [x.lower() for x in names] for n in proposed):
        raise lab.Invalid('Use only the requested package names')
    ids=[]
    for name in names+proposed:
        if not isinstance(name,str) or len(name)>80 or not re.fullmatch(_ID,name.lower()) or name.lower()==KIT:
            raise lab.Invalid('Invalid package name')
        if name.lower() not in ids:ids.append(name.lower())
    if len(ids)>3:raise lab.Invalid('Use at most three standalone libraries')
    return ids

def fetch(url,guard):
    client=internet.PublicHTTPS(guard)
    client.left=client.per_response=32*1024**2 if url.endswith('.nupkg') else 2*1024**2
    client.accept_files=True
    r=client.fetch(url)
    if r.status!=200:raise repo.NoProduct('หาแพ็กเกจที่ยืนยันได้จาก NuGet ไม่พบ')
    return r.body

def download(name,guard):
    root=ROOT+'-flatcontainer/'+name+'/'
    if name==KIT:v=VERSION
    else:
        versions=json.loads(fetch(root+'index.json',guard))['versions']
        stable=[x for x in versions if re.fullmatch(_VER,x)]
        if not stable:raise repo.NoProduct('ยังไม่มีรุ่นเสถียรของ '+name)
        v=stable[-1]
    url=root+v+'/'+name+'.'+v+'.nupkg'
    if name!=KIT:
        page=json.loads(fetch(ROOT+'/registration5-semver1/'+name+'/'+v+'.json',guard))
        catalog=page['catalogEntry']
        if (page['listed'] is not True or page['packageContent']!=url or
            not re.fullmatch(re.escape(ROOT)+r'/catalog0/data/[0-9.]+/'+re.escape(name+'.'+v+'.json'),catalog)):
            raise repo.Ineligible('ไม่พบหลักฐานที่ตรงกับรุ่นของ '+name)
        meta=json.loads(fetch(catalog,guard))
        if (meta['id'].lower()!=name or meta['version']!=v or meta.get('packageHashAlgorithm')!='SHA512'
            or not repo.license_ok(meta.get('licenseExpression')) or meta.get('vulnerabilities') or meta.get('deprecation')):
            raise repo.Ineligible('เงื่อนไขไลบรารีไม่ผ่านการตรวจ '+name)
    raw=fetch(url,guard)
    if name==KIT:
        if sha(raw)!=DIGEST:raise repo.Ineligible('รหัส Roslyn ไม่ตรง')
    elif base64.b64encode(hashlib.sha512(raw).digest()).decode()!=meta['packageHash']:
        raise repo.Ineligible('รหัสไลบรารีไม่ตรง')
    return raw,dict(id=name,version=v,sha256=sha(raw),license='MIT' if name==KIT else meta['licenseExpression'])

def extract(raw,kit):
    wanted={n+'.dll' for n in ('Microsoft.CodeAnalysis','Microsoft.CodeAnalysis.CSharp','Microsoft.CodeAnalysis.VisualBasic',
         'System.Buffers','System.Collections.Immutable','System.Memory','System.Reflection.Metadata','System.Runtime.CompilerServices.Unsafe',
         'System.Text.Encoding.CodePages','System.Threading.Tasks.Extensions','System.Numerics.Vectors')}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if len(z.infolist())>5000:raise ValueError()
        prefix='tasks/net472/' if kit else next(('lib/net'+v+'/' for v in
            ('48','472','471','47','462','461','46','452','451','45','40') if any(p.startswith('lib/net'+v+'/') and p.endswith('.dll') for p in z.namelist())),None)
        if not prefix:raise repo.Ineligible('ไลบรารีนี้ไม่มีรุ่น .NET Framework ที่ใช้ได้')
        files={};total=0
        for x in z.infolist():
            name=PurePosixPath(x.filename).name
            if x.filename!=prefix+name or not name.endswith('.dll') or kit and name not in wanted:continue
            total+=x.file_size
            if (not re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,73}\.dll',name) or os.path.isreserved(name)
                or total>32*1024**2 or x.file_size<256 or name.casefold() in {k.casefold() for k in files}
                or not kit and name.lower().startswith(('microsoft.codeanalysis','system.','mscorlib.','tool.'))):
                raise ValueError()
            files[name]=z.read(x)
        if not files or kit and set(files)!=wanted or not kit and len(files)>4:raise ValueError()
        return files

def provide(o,name,guard,report,check):
    guard()
    key='roslyn-package/'+name
    existing=o.get(key)
    folder=o.root/'NuGet'
    folder.mkdir(exist_ok=True)
    if not projects.safe(folder):raise ValueError()
    if existing:
        path=folder/(existing['sha256']+'.nupkg')
        if (existing['id']!=name or not re.fullmatch('[a-f0-9]{64}',existing['sha256'])
            or not projects.safe(path) or not path.is_file() or path.stat().st_size>32*1024**2 or repo.filehash(path)!=existing['sha256']
            or name==KIT and existing['sha256']!=DIGEST):raise repo.Ineligible('แพ็กเกจเดิมเปลี่ยนไป '+name)
        return existing
    if check:raise repo.NoProduct('ยังไม่มี '+name+' ในออฟฟิศ')
    report('กำลังเตรียม '+('คอมไพเลอร์ Roslyn' if name==KIT else 'ไลบรารี '+name)+' จาก NuGet')
    raw,row=download(name,guard)
    extract(raw,name==KIT)
    guard()
    path=folder/(row['sha256']+'.nupkg')
    with tempfile.NamedTemporaryFile(dir=folder,delete=False) as f:
        f.write(raw)
    try:
        os.replace(f.name,path)
    finally:Path(f.name).unlink(missing_ok=True)
    o.set(key,row)
    return row

def bind(team,who,lang,ids,check):
    def guard():team.o.windows.check(team.guard)
    try:
        with _LOCK:
            resources=[provide(team.o,p,guard,lambda m:team.report(who,m),check) for p in [KIT,*ids]]
        return dict(origin='compiler',language=lang,extension=COMPILERS[lang][1],package=KIT,version=VERSION,sha256=DIGEST,resources=resources)
    except (OSError,KeyError,TypeError,ValueError,zipfile.BadZipFile) as e:raise repo.Ineligible('ตรวจไฟล์สำหรับคอมไพล์ไม่ผ่าน') from e

def extension(b):
    lang=b['language']
    if (b['package']!=KIT or b['origin']!='compiler' or b['version']!=VERSION or b['sha256']!=DIGEST
        or b['extension']!=COMPILERS[lang][1] or not 1<=len(b['resources'])<=4):raise ValueError()
    return b['extension']

def resolve(code,o,guard):
    b=code['runtime']
    extension(b)
    o.windows.check(guard)
    for i,row in enumerate(b['resources']):
        p=row['id']
        if ((i==0)!=(p==KIT) or not re.fullmatch(_ID,p) or
            provide(o,p,guard,None,True)!=row):raise repo.Ineligible('ไลบรารีถูกเปลี่ยนหลังตรวจ')
    return o.root/'NuGet',{}

def invoke(name,modules,suffix,source,data,args=()):
    exe=capsule.host().with_name(name+'.exe')
    hashes=''.join(sha(v)+' '+k+'\n' for k,v in modules.items()).encode('ascii')
    packet=struct.pack('<II',len(hashes),len(source))+hashes+source+data
    with tempfile.TemporaryDirectory(prefix='Zorju-CLR-') as tmp:
        target=Path(tmp)/exe.name
        target.write_bytes(exe.read_bytes())
        for k,v in modules.items():(target.parent/k).write_bytes(v)
        return capsule.run(target,repo.filehash(exe),args,packet,copy_as='script-'+suffix)

def execute(code,inputs,o,guard):
    root,_=resolve(code,o,guard)
    b=code['runtime']
    src=code['source'].encode('utf8')
    if not 1<=len(inputs)<=32 or sum(len(s.encode('utf8')) for s in inputs)>lab.MAX_BYTES:raise lab.Invalid('ข้อมูลมากเกินกำหนด')
    key=sha(src+json.dumps(b,sort_keys=True).encode())
    try:
        with _LOCK:
            libs={}
            for row in b['resources'][1:]:
                raw=(root/(row['sha256']+'.nupkg')).read_bytes()
                if sha(raw)!=row['sha256']:raise ValueError()
                for name,data in extract(raw,False).items():
                    if name.lower() in [k.lower() for k in libs]:raise ValueError()
                    libs[name]=data
            if len(libs)>10:raise ValueError()
            cache=getattr(o,'clr_cache',{})
            binary=cache.get(key)
            if not binary:
                raw=(root/(DIGEST+'.nupkg')).read_bytes()
                if sha(raw)!=DIGEST:raise ValueError()
                compiler=extract(raw,True)
                o.windows.check(guard)
                binary=invoke('CompilerBridge',{**compiler,**libs},b['extension'],src,b'',list(libs))
                if not binary.startswith(b'MZ') or not 256<len(binary)<=120000:raise ValueError()
                if len(cache)>=24:cache.pop(next(iter(cache)))
                cache[key]=binary
                o.clr_cache=cache
        out=[];total=0
        for s in inputs:
            o.windows.check(guard)
            data=invoke('ManagedRunner',libs,'clr',binary,s.encode('utf8'))
            total+=len(data)
            if total>lab.MAX_BYTES:raise ValueError()
            out.append(data.decode('utf8').replace('\r\n','\n'))
        o.windows.check(guard)
        return out
    except capsule.ScriptError as exc:raise lab.Invalid(str(exc)) from exc
    except (OSError,ValueError,free_catalog.Unavailable,zipfile.BadZipFile) as exc:raise lab.Invalid('ตรวจการคอมไพล์หรือรันในพื้นที่แยกไม่ผ่าน') from exc
