"""Fixed Windows setup recipes. No commands, switches, paths or URLs from a model."""
from __future__ import annotations
import ctypes,json,os,re,subprocess,threading,time
from contextlib import contextmanager
from pathlib import Path
import winrepo as repo
import projects,work

class SetupError(repo.WindowsError):pass
class Existing(SetupError):pass
class NotApplicable(SetupError):pass
_REG=r'Software\Microsoft\Windows\CurrentVersion\Uninstall'
_GATE=threading.Lock()
# Run an inbox cmdlet by its module-qualified name. The file name is data, never part of the expression.
_VERIFY=r"""
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$s=Microsoft.PowerShell.Security\Get-AuthenticodeSignature -LiteralPath $env:ZORJU_CANDIDATE
[ordered]@{status=$s.Status.ToString();subject=$s.SignerCertificate.Subject;thumbprint=$s.SignerCertificate.Thumbprint;type=$s.SignatureType.ToString()} | Microsoft.PowerShell.Utility\ConvertTo-Json -Compress
"""

def system32():
    buf=ctypes.create_unicode_buffer(32768)
    n=ctypes.windll.kernel32.GetSystemDirectoryW(buf,len(buf))
    if not 0<n<len(buf):raise SetupError('หาโฟลเดอร์ระบบ Windows ไม่พบ')
    return Path(buf.value)

def environment():
    system=system32()
    env={k:v for k,v in os.environ.items() if k.upper() in {
        'USERPROFILE','USERNAME','USERDOMAIN','HOMEDRIVE','HOMEPATH','SYSTEMDRIVE','PROGRAMDATA',
        'PROGRAMFILES','PROGRAMFILES(X86)','PROGRAMW6432','COMMONPROGRAMFILES','COMMONPROGRAMW6432',
        'COMMONPROGRAMFILES(X86)','PUBLIC','ALLUSERSPROFILE','PROCESSOR_ARCHITECTURE','NUMBER_OF_PROCESSORS',
        'COMPUTERNAME','OS','TEMP','TMP','APPDATA'}}
    env.update(SystemRoot=str(system.parent),WINDIR=str(system.parent),LOCALAPPDATA=str(repo.local()),
        PATH=str(system)+';'+str(system.parent),ComSpec=str(system/'cmd.exe'),
        PSModulePath=str(system/'WindowsPowerShell/v1.0/Modules'))
    return env

def child(argv,timeout,**kwargs):
    try:
        return subprocess.run(list(map(str,argv)),shell=False,creationflags=subprocess.CREATE_NO_WINDOW,
            stdin=subprocess.DEVNULL,timeout=timeout,cwd=str(system32()),**kwargs)
    except subprocess.TimeoutExpired as e:
        raise SetupError('Windows ใช้เวลานานเกินกำหนด ให้ตรวจสถานะเดิมก่อนเริ่มใหม่') from e
    except OSError as e:
        raise SetupError('Windows ไม่อนุญาตให้เริ่มขั้นตอนนี้') from e

def signature(path):
    p=child([system32()/'WindowsPowerShell/v1.0/powershell.exe','-NoLogo','-NoProfile','-NonInteractive','-Command',_VERIFY],60,
             env=environment()|{'ZORJU_CANDIDATE':str(path)},capture_output=True)
    try:
        s=json.loads(p.stdout.decode('utf-8-sig'))
        if (p.returncode or s['status']!='Valid' or s['type']!='Authenticode' or not 3<len(s['subject'])<=1024
                or not re.fullmatch('[a-fA-F0-9]{40}',s['thumbprint'])):raise ValueError()
        return dict(signer=s['subject'],certificate=s['thumbprint'].upper())
    except (ValueError,KeyError,TypeError,UnicodeError,RecursionError) as e:
        raise NotApplicable('Windows ไม่ยืนยันลายเซ็นของตัวติดตั้ง จึงยังไม่เปิดไฟล์') from e

@contextmanager
def locked_file(path,digest):
    """Hold a read-only, no-write/no-delete Win32 handle from hashing through setup."""
    from ctypes import wintypes as wt
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.CreateFileW.restype=wt.HANDLE
    k.CreateFileW.argtypes=[wt.LPCWSTR,wt.DWORD,wt.DWORD,wt.LPVOID,wt.DWORD,wt.DWORD,wt.HANDLE]
    k.CloseHandle.argtypes=[wt.HANDLE]
    handle=k.CreateFileW(str(path),0x80000000,1,None,3,0x0200000,None)
    if handle in (None,ctypes.c_void_p(-1).value):raise SetupError('ไม่สามารถล็อกไฟล์เพื่อตรวจตัวติดตั้ง')
    try:
        if not projects.safe(path) or path.stat().st_nlink!=1 or repo.filehash(path)!=digest:
            raise SetupError('ตัวติดตั้งเปลี่ยนไปก่อนเริ่มงาน')
        yield
    finally:k.CloseHandle(handle)

def directory(*parts,create=False):
    path=repo.local()
    for part in ('',*parts):
        path=path/part
        if create:path.mkdir(exist_ok=True)
        if os.path.lexists(path) and (not projects.safe(path) or not path.is_dir()):
            raise SetupError('ตำแหน่งติดตั้งมีทางลัดหรือชื่อซ้ำที่ไม่ใช่แฟ้ม')
    return path

def program_files():
    buf=ctypes.create_unicode_buffer(32768)
    if ctypes.windll.shell32.SHGetFolderPathW(None,38,None,0,buf) or not buf.value:
        raise SetupError('ไม่พบตำแหน่งโปรแกรมส่วนกลางของ Windows')
    return Path(buf.value)

def destination(package):
    if not repo.safe_id(package):raise SetupError('รหัสโปรแกรมผิดรูปแบบ')
    return directory('Programs','ZorjuTools',package)

def receipts(create=False):return directory('Zorju','VerifiedPrograms',create=create)

@contextmanager
def exclusive(guard):
    """One install transaction across offices sharing this Windows login."""
    import msvcrt
    guard()
    while not _GATE.acquire(timeout=.35):guard()
    try:
        path=receipts(True)/'install.lock'
        if os.path.lexists(path) and (not projects.safe(path) or not path.is_file()):raise SetupError('แฟ้มล็อกการติดตั้งไม่ถูกต้อง')
        with path.open('a+b') as f:
            while True:
                guard()
                try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1);break
                except OSError as e:
                    if e.errno not in (11,13,36):raise
                    time.sleep(.35)
            try:yield
            finally:msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
    finally:_GATE.release()

def registry():
    import winreg
    for hive in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_64KEY,winreg.KEY_WOW64_32KEY):
            access=winreg.KEY_READ|view
            try:key=winreg.OpenKey(hive,_REG,0,access)
            except FileNotFoundError:continue
            with key:
                for i in range(winreg.QueryInfoKey(key)[0]):
                    try:
                        code=winreg.EnumKey(key,i)
                        with winreg.OpenKey(key,code,0,access) as entry:
                            def field(s):
                                try:v=winreg.QueryValueEx(entry,s)[0]
                                except OSError:return ''
                                return v.strip().strip('"') if isinstance(v,str) else ''
                            yield dict(product=code,name=field('DisplayName'),location=field('InstallLocation'),
                                version=field('DisplayVersion'),publisher=field('Publisher'),
                                scope='user' if hive==winreg.HKEY_CURRENT_USER else 'machine')
                    except FileNotFoundError:continue

def equal_version(v,expected):
    # Some installers omit the packaging revision after "-" in their Windows entry.
    actual=re.sub(r'(?:-x64| \(x64\)| \(64-bit\))$','',v,flags=re.I)
    return bool(actual and actual.casefold().lstrip('v') in (expected.casefold().lstrip('v'),expected.split('-',1)[0].casefold().lstrip('v')))

def matches(entry,item,product=''):
    if product and entry['product'].casefold()==product.casefold():return True
    return repo.normalized(item['name'])==repo.normalized(entry['name'])

def no_conflict(item,product):
    if os.path.lexists(destination(item['id'])):
        raise Existing('พบแฟ้มติดตั้งเดิม จะไม่เขียนทับหรือลงซ้ำ')
    if any(matches(row,item,product) for row in registry()):
        raise Existing('พบโปรแกรมที่ติดตั้งอยู่แล้ว จึงไม่เขียนทับรุ่นเดิม')
    if repo.winget(['list','--source','winget','--id',item['id'],'--exact'],optional=True).strip():
        raise Existing('WinGet พบรุ่นเดิมในเครื่อง จึงไม่ติดตั้งซ้ำ')

def machine_directory(row):
    root=program_files()
    location=Path(row['location'])
    if not location.is_absolute() or '..' in location.parts or location==root or not location.is_relative_to(root):
        raise SetupError('ตำแหน่งโปรแกรมของทุกบัญชีอยู่นอก Program Files')
    check=root
    for part in location.relative_to(root).parts:
        check=check/part
        if not projects.safe(check) or not check.is_dir():raise SetupError('โฟลเดอร์โปรแกรมส่วนกลางมีทางลัด')
    return location

def registered(item,product='',*,existing=None):
    target=destination(item['id'])
    for row in (registry() if existing is None else existing):
        if row['scope']!=item.get('scope','user') or not row['name'] or not matches(row,item,product):continue
        if not equal_version(row['version'],item['version']):continue
        if item.get('scope')=='machine':
            machine_directory(row)
            return row
        if row['location'] and Path(row['location'])!=target:continue
        if not row['location'] and not product:continue
        return row
    raise SetupError('Windows ไม่พบรายการติดตั้งในบัญชีนี้ที่ตรงกับรุ่นและตำแหน่งที่ตรวจ')

def recipe(item,meta,installer,target):
    # Refuse nonstandard command fragments. Even signed manifests cannot pass arbitrary switches to the host.
    custom=meta.get('custom') or ''
    if not isinstance(custom,str):raise SetupError('รูปแบบการติดตั้งผิดปกติ')
    kind=item['kind']
    if kind=='inno' and custom.upper().strip() in ('','/CURRENTUSER'):
        tasks=['/TASKS=noassocfiles,nomodpath,noridkinstall'] if item['id'].casefold().startswith('rubyinstallerteam.ruby.') else []
        return [installer,'/SP-','/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/NOCLOSEAPPLICATIONS',
            '/NORESTARTAPPLICATIONS','/CURRENTUSER','/DIR='+str(target),*tasks]
    if kind=='nullsoft' and not custom:
        # /D is required to be last and unquoted. A path that would need quoting is unsupported.
        if not re.search(r'\s',str(target)):return [installer,'/S','/D='+str(target)]
    if kind in ('msi','wix') and not custom:
        setting=re.fullmatch(r'(INSTALLDIR|INSTALLFOLDER|APPLICATIONFOLDER|TARGETDIR|APPDIR)="?<INSTALLPATH>"?',meta.get('location',''))
        if setting:
            return [system32()/'msiexec.exe','/i',installer,'/qn','/norestart','ALLUSERS=2','MSIINSTALLPERUSER=1',setting[1]+'='+str(target)]
    raise NotApplicable('ยังไม่มีวิธีติดตั้งรุ่นนี้แบบเฉพาะบัญชีโดยไม่ส่งคำสั่งพิเศษจากภายนอก')

def launch(argv,guard):
    if ctypes.windll.shell32.IsUserAnAdmin():raise SetupError('เปิด Zorju แบบบัญชีปกติเพื่อติดตั้งเฉพาะผู้ใช้นี้')
    guard()
    p=child(argv,600,env=environment(),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    if p.returncode:raise SetupError('ตัวติดตั้ง Windows จบด้วยรหัส '+str(p.returncode)+' จึงยังไม่ยืนยันผล')

def executable(root,relative):
    if not isinstance(relative,str) or not re.fullmatch(r'(?:bin/)?[a-zA-Z0-9_.+ -]{1,110}\.exe',relative,re.I):raise SetupError('ชื่อไฟล์โปรแกรมผิดรูปแบบ')
    path=root/relative
    if (not projects.safe(root) or not projects.safe(path.parent) or not projects.safe(path)
            or not path.is_file() or path.stat().st_nlink!=1 or not 1024<path.stat().st_size<650*1024**2):
        raise SetupError('ไม่พบไฟล์โปรแกรม Windows ที่ตรวจสอบได้')
    return path

def binaries(item,meta,root=None):
    root=root or destination(item['id'])
    names=meta['commands']+[item['name'],item['id'].split('.')[-1]]
    priority=[repo.normalized(x) for x in names]
    found=[]
    for sub in (root,root/'bin'):
        if not sub.is_dir() or not projects.safe(sub):continue
        for file in sub.glob('*.exe'):
            if re.search(r'^(?:unins|uninstall|update|setup|maintenancetool|crash)',file.stem,re.I):continue
            rel=file.relative_to(root).as_posix()
            try:exe=executable(root,rel)
            except SetupError:continue
            n=repo.normalized(file.stem)
            score=priority.index(n) if n in priority else len(priority)
            found.append((score,-exe.stat().st_size,rel))
    if not found:raise SetupError('Windows ลงทะเบียนแล้ว แต่ยังตรวจไฟล์โปรแกรมหลักไม่ได้')
    return {rel:repo.filehash(root/rel) for _,_,rel in sorted(found)[:32]}

def machine_install(item,meta,installer,proof,guard,report,on_start):
    """Only an explicit whole-machine work order can reach this path. Let WinGet and Windows handle UAC."""
    if item.get('scope')!='machine' or proof['relation'] not in ('installer-link','publisher-hash'):
        raise SetupError('การลงทั้งเครื่องต้องพบลิงก์หรือรหัสไฟล์ตรงบนเว็บผู้พัฒนา')
    with locked_file(installer,item['sha256']):
        signed=signature(installer)
        no_conflict(item,meta['product'])
        guard()
        repo.verify_source()
        row={k:item[k] for k in ('name','id','version','scope')}
        if repo.inspect(row)!=item:raise SetupError('รายละเอียดรุ่นเปลี่ยนก่อนลงทั้งเครื่อง จึงหยุดไว้ก่อน')
        start=dict(item=item,meta=meta,proof=proof,**signed,started=int(time.time()))
        report('กำลังลง '+item['name']+' ให้ทุกบัญชี ถ้า Windows ถามสิทธิ์ผู้ดูแล ให้เจ้าของตรวจและยืนยันเอง')
        guard()
        on_start(start)
        repo.winget(['install',*repo.args_for(item),'--installer-type',item['kind'],
                     '--silent','--skip-dependencies','--no-upgrade'],timeout=720)
    return complete(start)

def install(item,meta,installer,proof,guard,report,on_start):
    if item.get('scope')=='machine':return machine_install(item,meta,installer,proof,guard,report,on_start)
    root=destination(item['id'])
    argv=recipe(item,meta,installer,root)
    directory('Programs','ZorjuTools',create=True)
    with locked_file(installer,item['sha256']):
        report('ตรวจลายเซ็นและรหัสไฟล์ของ '+item['name']+' กับ Windows')
        signed=signature(installer)
        no_conflict(item,meta['product'])
        guard()
        start=dict(item=item,meta=meta,proof=proof,**signed,started=int(time.time()))
        on_start(start)
        report('กำลังลง '+item['name']+' เฉพาะบัญชี Windows นี้')
        launch(argv,guard)
    return complete(start)

def libraries(folder):
    total=0
    result={}
    if not projects.safe(folder):raise SetupError('ที่อยู่ของตัวรันไม่ปลอดภัย')
    files=list(folder.glob('*.dll'))
    for sub in folder.glob('*_dlls'):
        if not re.fullmatch('[a-zA-Z0-9_+-]{1,60}_dlls',sub.name) or not projects.safe(sub) or not sub.is_dir():
            raise SetupError('แฟ้มไลบรารีอาจเป็นทางลัด')
        files.extend(sub.glob('*.dll'))
        files.extend(sub.glob('*.manifest'))
    for p in sorted(files):
        if not re.fullmatch(r'[A-Za-z0-9_+-][A-Za-z0-9._+-]{0,110}\.(?:dll|manifest)',p.name,re.I):continue
        if not projects.safe(p) or not p.is_file() or p.stat().st_nlink!=1 or p.stat().st_size<256:
            raise SetupError('ไลบรารีของโปรแกรมมีไฟล์ที่ยืนยันไม่ได้')
        total+=p.stat().st_size
        if total>268435456 or len(result)>=160:raise SetupError('ไลบรารีของตัวรันใหญ่เกินพื้นที่แยก')
        result[p.relative_to(folder).as_posix()]=repo.filehash(p)
    return result

def complete(start):
    item,meta=start['item'],start['meta']
    entry=registered(item,meta['product'])
    root=machine_directory(entry) if item.get('scope')=='machine' else destination(item['id'])
    files=binaries(item,meta,root)
    modules={}
    for directory in {Path(rel).parent.as_posix() for rel in files}:
        try:modules[directory]=libraries(root/directory)
        except SetupError:continue # May be installed as an ordinary app, never as a script runner.
    return dict(start,modules=modules,location=str(root),registration=entry['product'],display=entry['name'],files=files,verified=int(time.time()))

def verify(record):
    item=record['item']
    row=registered(item,record['registration'])
    root=machine_directory(row) if item.get('scope')=='machine' else destination(item['id'])
    if root!=Path(record.get('location',str(root))):raise SetupError('ที่อยู่โปรแกรมเปลี่ยนไปหลังติดตั้ง')
    for rel,digest in record['files'].items():
        if repo.filehash(executable(root,rel))!=digest:raise SetupError('ไฟล์โปรแกรมเปลี่ยนไป ต้องตรวจรุ่นใหม่ก่อนใช้งาน')
    if not record['files']:raise SetupError('ไม่พบหลักฐานไฟล์โปรแกรม')
    return root
