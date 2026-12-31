"""Local model catalogue, hardware advice, and explicit one-click Ollama setup."""
import ctypes as c
import hashlib,json,os,re,shutil,subprocess,tempfile,threading,time,uuid
from pathlib import Path
from urllib.request import Request,urlopen
import native_setup,work,winrepo

GIB=1024**3
# Tag, conservative download size in GB, minimum RAM, suggested dedicated VRAM.
CATALOG=(('qwen3.5:0.8b',1.3,6,2),('qwen3.5:2b',3.1,8,4),
         ('qwen3.5:4b',4.0,12,6),('qwen3.5:9b',7.6,16,12))
SETUP_URL='https://github.com/ollama/ollama/releases/download/v0.40.26/OllamaSetup.exe'
SETUP_SHA='c9863bd8abebee1edc956b10513ee80e553e8a9e23c23b3b2ba342e9d4ffcd66'
SETUP_SIZE=2109369192

def graphics():
    """Read dedicated memory via IDXGIAdapter. Do not pool multiple cards."""
    class Desc(c.Structure):
        _fields_=[('name',c.c_wchar*128),('vendor',c.c_uint),('device',c.c_uint),
            ('subsystem',c.c_uint),('revision',c.c_uint),('video',c.c_size_t),
            ('system',c.c_size_t),('shared',c.c_size_t),('luid',c.c_longlong)]
    ptr=c.c_void_p
    def method(obj,slot,*args):
        table=c.cast(obj,c.POINTER(c.POINTER(ptr))).contents
        return c.WINFUNCTYPE(c.c_long,ptr,*args)(table[slot])
    factory=ptr()
    iid=uuid.UUID('7b7166ec-21c7-44ae-b21a-c9ae321ae369').bytes_le
    dx=c.WinDLL(str(native_setup.system32()/'dxgi.dll'))
    if dx.CreateDXGIFactory(iid,c.byref(factory))!=0:return []
    cards=[]
    try:
        for i in range(32):
            adapter=ptr()
            if method(factory,7,c.c_uint,c.POINTER(ptr))(factory,i,c.byref(adapter))!=0:break
            try:
                desc=Desc()
                if method(adapter,8,c.POINTER(Desc))(adapter,c.byref(desc))==0 and desc.vendor!=0x1414:
                    cards.append((round(desc.video/GIB,1),desc.name))
            finally:method(adapter,2)(adapter)
    finally:method(factory,2)(factory)
    return cards

def space(path):
    folder=Path(path).absolute()
    while folder!=folder.parent and not folder.exists():folder=folder.parent
    try:return round(shutil.disk_usage(folder).free/GIB,1)
    except OSError:return 0

def machine():
    ram=0
    cards=[]
    if os.name=='nt':
        stats=(c.c_ulonglong*8)()
        stats[0]=c.sizeof(stats)
        if c.windll.kernel32.GlobalMemoryStatusEx(stats):ram=round(stats[1]/GIB,1)
        try:cards=graphics()
        except (AttributeError,OSError,ValueError):pass
    vram,gpu=max(cards,default=(0,''))
    return dict(ram=ram,vram=vram,gpu=gpu,threads=os.cpu_count() or 1,
                free=space(os.getenv('OLLAMA_MODELS') or Path.home()/'.ollama'/'models'))

def recommend(spec,installed,needs_runtime):
    budget=spec['free']-(7 if needs_runtime else 0)
    options=[]
    for name,size,ram,video in CATALOG:
        present=name in installed
        fits=spec['ram']>=ram-.6 and (present or budget>=size+1)
        cpu_ok=(size<=1.3 or (size<=3.1 and spec['threads']>=4 and spec['ram']>=11.4)
                or (size<=4 and spec['threads']>=8 and spec['ram']>=23.4))
        options.append(dict(name=name,gb=size,installed=present,space=present or budget>=size+1,
                         suitable=fits and (spec['vram']>=video-.3 or cpu_ok)))
    best=next((x for x in reversed(options) if x['suitable']),None)
    return dict(machine=spec,options=options,recommended=best['name'] if best else '',needsRuntime=needs_runtime)

def local_exe():
    for key,sub in [('LOCALAPPDATA','Programs/Ollama/ollama.exe'),('ProgramFiles','Ollama/ollama.exe')]:
        if os.getenv(key):
            exe=Path(os.environ[key])/sub
            if exe.is_file():return exe

def running():
    try:return bool(work.api(work.OLLAMA+'/api/version',timeout=2).get('version'))
    except (OSError,ValueError,AttributeError):return False

def verify_vendor(path):
    subject=native_setup.signature(path)['signer']
    if not re.search(r'(?:^|, )O="?Ollama Inc\."?(?:,|$)',subject,re.I):
        raise work.Blocked('ยืนยันผู้เผยแพร่ Ollama ไม่ได้')

def prepare_runtime(update,check,approved):
    if running():return
    exe=local_exe()
    if not exe:
        if approved is not True:raise work.Blocked('ต้องเลือกติดตั้ง Ollama ก่อนดาวน์โหลดสมอง')
        if space(os.environ['LOCALAPPDATA'])<7:raise work.Blocked('พื้นที่สำหรับติดตั้ง Ollama ไม่พอ')
        check()
        update('ดาวน์โหลด Ollama',0)
        with tempfile.TemporaryDirectory(prefix='Zorju-') as folder:
            path=Path(folder)/'OllamaSetup.exe'
            digest=hashlib.sha256()
            with urlopen(SETUP_URL,timeout=90) as src,path.open('xb') as dest:
                while block:=src.read(1024*1024):
                    check()
                    if dest.tell()+len(block)>SETUP_SIZE:raise work.Blocked('ขนาดโปรแกรมไม่ตรง')
                    dest.write(block);digest.update(block)
                    update('ดาวน์โหลด Ollama',int(100*dest.tell()/SETUP_SIZE))
            if path.stat().st_size!=SETUP_SIZE or digest.hexdigest()!=SETUP_SHA:raise work.Blocked('ไฟล์ Ollama ไม่ผ่านการตรวจสอบ')
            with native_setup.locked_file(path,SETUP_SHA):
                verify_vendor(path);check()
                update('กำลังติดตั้ง Ollama',None)
                proc=native_setup.child([path,'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/SP-'],900,
                          env=native_setup.environment(),capture_output=True)
                if proc.returncode:raise work.Blocked('ติดตั้ง Ollama ไม่สำเร็จ')
        for _ in range(12):
            check()
            if running():return
            time.sleep(.5)
        exe=local_exe()
    if not exe:raise work.Blocked('กรุณาเปิด Ollama แล้วลองใหม่')
    update('กำลังเปิด Ollama ในเครื่อง',None)
    with native_setup.locked_file(exe,winrepo.filehash(exe)):
        verify_vendor(exe);check()
        env=os.environ.copy()
        env.update(OLLAMA_HOST='127.0.0.1:11434',OLLAMA_NO_CLOUD='1')
        subprocess.Popen([str(exe),'serve'],shell=False,cwd=exe.parent,env=env,creationflags=subprocess.CREATE_NO_WINDOW,
                         stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    for _ in range(35):
        check()
        if running():return
        time.sleep(.5)
    raise work.Blocked('ยังเชื่อมต่อ Ollama ไม่ได้ ลองเปิดโปรแกรมอีกครั้ง')

def pull(name,update,check):
    if not isinstance(name,str) or name not in {x[0] for x in CATALOG}:raise work.Blocked('เลือกรุ่นที่มีในรายการเท่านั้น')
    req=Request(work.OLLAMA+'/api/pull',data=json.dumps(dict(model=name,stream=True)).encode(),
                headers={'Content-Type':'application/json','X-GPU-Project':'zorju'})
    ok=False
    update('กำลังเตรียมไฟล์สมอง',None)
    with work.http.open(req,timeout=120) as stream:
        for line in stream:
            check()
            row=json.loads(line)
            if row.get('error'):raise work.Blocked('Ollama ดาวน์โหลดไม่สำเร็จ ตรวจการเชื่อมต่อ พื้นที่ว่าง และรุ่นของ Ollama')
            if row.get('status')=='success':ok=True;break
            total=row.get('total') or 0
            if total:
                done=row.get('completed',0)
                update('ดาวน์โหลดชิ้นส่วน %.2f / %.2f GB'%(done/1e9,total/1e9),min(100,int(100*done/total)))
            elif 'verif' in row.get('status',''):update('กำลังตรวจไฟล์',None)
    check()
    if not ok or name not in work.models():raise work.Blocked('ยังยืนยันโมเดลในเครื่องไม่ได้')

class Manager:
    def __init__(self,office):
        self.office=office
        self.stop=threading.Event()
        self.lock=threading.Lock()
    def scan(self):
        missing=not running() and not local_exe()
        self.office.emit('catalog',**recommend(machine(),self.office.available,missing))
    def start(self,name,approved):
        if not isinstance(name,str) or name not in {x[0] for x in CATALOG} or not self.lock.acquire(False):
            self.office.emit('download',error='เลือกรุ่นในรายการและดาวน์โหลดครั้งละหนึ่งรุ่น')
            return
        self.stop.clear()
        threading.Thread(target=self.install,args=(name,approved),daemon=True).start()
    def install(self,name,approved):
        office=self.office
        last=0
        def update(label,percent):
            nonlocal last
            if percent not in (None,0,100) and time.monotonic()-last<.25:return
            last=time.monotonic()
            office.emit('download',name=name,label=label,percent=percent)
        def check():
            if self.stop.is_set() or office.stop.is_set():raise work.Blocked('หยุดการดาวน์โหลดแล้ว')
        try:
            check()
            if name not in work.models():
                row=next(r for r in recommend(machine(),[],not running() and not local_exe())['options'] if r['name']==name)
                if not row['space']:raise work.Blocked('พื้นที่ว่างไม่พอสำหรับรุ่นนี้')
                prepare_runtime(update,check,approved)
                check();pull(name,update,check)
            check()
            with office.lock:
                office.available=work.models()
                if name not in office.available:raise work.Blocked('ไม่พบโมเดลหลังติดตั้ง')
                check()
                office.state()
            self.scan()
            check()
            office.emit('download',name=name,done=True)
        except work.Blocked as e:office.emit('download',name=name,error=str(e))
        except Exception:office.emit('download',name=name,error='ดาวน์โหลดไม่สำเร็จ ตรวจเครือข่ายและ Ollama แล้วลองใหม่')
        finally:self.lock.release()
