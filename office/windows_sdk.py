"""Install verified native Windows SDKs per user. Never evaluate installer commands from package metadata."""
import contextlib,hashlib,http.client,json,os,re,shutil,socket,ssl,stat,tarfile,tempfile,threading,time,tomllib,zipfile
from pathlib import Path
from urllib.parse import urlsplit,urljoin
import native_setup as setup,projects,winrepo as repo,internet,work

LOCK=threading.RLock()
TARGET='x86_64-pc-windows-gnu'
SLUG=r'[a-z][a-z0-9_-]{0,45}'
ID=r'[a-zA-Z0-9_+.-]{1,60}'
HEX=r'[a-f0-9]{64}'
def require(ok,why='ข้อมูลชุดพัฒนา Windows ไม่ครบหรือไฟล์ถูกแก้ไข'):
    if not ok:raise repo.Ineligible(why)
def match(p,s):return isinstance(s,str) and bool(re.fullmatch(p,s))
def folder(create=False):return setup.directory('Programs','ZorjuTools','Compilers',create=create)
def checksum(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def fetch(url,guard,out=None,digest=None):
    if out:require(match(HEX,digest) or match('[a-f0-9]{128}',digest))
    for _ in range(6):
        guard()
        u=urlsplit(url)
        require(u.scheme=='https' and u.hostname and u.netloc==u.hostname and not re.search(r'[\x00-\x20\\]',url))
        # Pin every hop to a public IP, preserve SNI, do not forward any browser credentials.
        conn=http.client.HTTPSConnection(u.hostname,timeout=40,context=ssl.create_default_context())
        try:
            ip=internet.public(u.hostname)[0]
            stream=socket.create_connection((ip,443),timeout=18)
            with stream:
                conn.sock=conn._context.wrap_socket(stream,server_hostname=u.hostname)
                conn.request('GET',u.path+('?'+u.query if u.query else ''),headers={'User-Agent':'Zorju-Windows/8.7','Accept-Encoding':'identity'})
                r=conn.getresponse()
                if r.status in (301,302,303,307,308):
                    url=urljoin(url,r.getheader('Location',''))
                    continue
                require(r.status==200,'ดาวน์โหลดชุดภาษาจาก '+u.hostname+' ไม่สำเร็จ ('+str(r.status)+')')
                if not out:
                    data=r.read(8388609)
                    require(len(data)<=8388608)
                    return data
                h=(hashlib.sha512() if len(digest)==128 else hashlib.sha256());total=0;end=time.monotonic()+420
                with out.open('xb') as f:
                    while chunk:=r.read(512*1024):
                        guard();total+=len(chunk)
                        require(total<=600*1024*1024 and time.monotonic()<end,'ชุดพัฒนามีขนาดใหญ่หรือดาวน์โหลดนานเกินไป')
                        f.write(chunk);h.update(chunk)
                require(h.hexdigest()==digest,'รหัส SHA-256 ของชุดภาษาไม่ตรงกับต้นทาง')
                return
        finally:conn.close()
    raise repo.Ineligible('เว็บส่งต่อหลายครั้งเกินไป')

def releases(name,guard):
    def get(url):return json.loads(fetch(url,guard))
    if name=='winlibs':
        doc=get('https://api.github.com/repos/brechtsanders/winlibs_mingw/releases/latest')
        f=next(a for a in doc['assets'] if a['name'].startswith('winlibs-x86_64-posix-seh-gcc-') and '-llvm-' not in a['name'] and 'ucrt' in a['name'] and a['name'].endswith('.zip'))
        url=f['browser_download_url']
        require(url.startswith('https://github.com/brechtsanders/winlibs_mingw/releases/download/'))
        return doc['tag_name'],[(url,f['digest'].removeprefix('sha256:'),'zip','mingw64')]
    if name=='rust':
        data=fetch('https://static.rust-lang.org/dist/channel-rust-stable.toml',guard)
        sha=fetch('https://static.rust-lang.org/dist/channel-rust-stable.toml.sha256',guard).split()[0].decode()
        require(hashlib.sha256(data).hexdigest()==sha)
        doc=tomllib.loads(data.decode())
        version=doc['pkg']['rustc']['version'].split()[0]
        pieces=[]
        for k in ['rustc','rust-std','rust-mingw']:
            d=doc['pkg'][k]['target'][TARGET]
            require(d['available'] and d['xz_url'].startswith('https://static.rust-lang.org/dist/'))
            prefix=f'{k}-{version}-{TARGET}/'+(k if k!='rust-std' else k+'-'+TARGET)
            pieces.append((d['xz_url'],d['xz_hash'],'tar',prefix))
        return version,pieces
    if name=='go':
        row=next(v for v in get('https://go.dev/dl/?mode=json') if v.get('stable'))
        f=next(a for a in row['files'] if a['os']=='windows' and a['arch']=='amd64' and a['kind']=='archive')
        require(match(r'go[0-9.]+\.windows-amd64\.zip',f['filename']))
        return row['version'][2:],[('https://dl.google.com/go/'+f['filename'],f['sha256'],'zip','go')]
    if name=='jdk':
        row=get('https://api.adoptium.net/v3/assets/latest/21/hotspot?architecture=x64&image_type=jdk&os=windows&vendor=eclipse')[0]
        f=row['binary']['package']
        require(f['link'].startswith('https://github.com/adoptium/temurin21-binaries/releases/download/'))
        return row['version']['semver'],[(f['link'],f['checksum'],'zip',row['release_name'])]
    if name=='fmt':
        doc=get('https://api.github.com/repos/fmtlib/fmt/releases/latest')
        version=doc['tag_name']
        f=next(a for a in doc['assets'] if a['name']=='fmt-'+version+'.zip')
        require(f['browser_download_url'].startswith('https://github.com/fmtlib/fmt/releases/download/'))
        return version,[(f['browser_download_url'],f['digest'].removeprefix('sha256:'),'zip','fmt-'+version)]
    # Use only declarative download fields of the community's main bucket; never execute its scripts.
    require(match(SLUG,name))
    spec=get('https://raw.githubusercontent.com/ScoopInstaller/Main/master/bucket/'+name+'.json')
    license=spec['license']
    if isinstance(license,dict):license=license['identifier']
    require(repo.license_ok(license),'ยืนยันสิทธิ์ใช้ฟรีของ '+name+' ไม่ได้')
    fields=spec|spec.get('architecture',{}).get('64bit',{})
    url=fields['url']
    require(isinstance(url,str) and urlsplit(url).path.endswith('.zip') and match(HEX,fields['hash']),'ต้องเป็นชุดพัฒนา ZIP แบบ Windows x64 พร้อมรหัสตรวจสอบ')
    return spec['version'],[(url.split('#')[0],fields['hash'],'zip',fields.get('extract_dir',''))]

def unpack(archive,root,kind,prefix,guard):
    count=total=0
    prefix=prefix.strip('/')
    def copy(name,size,src):
        nonlocal count,total
        if prefix and not name.startswith(prefix+'/'):return
        rel=name[len(prefix)+1:] if prefix else name
        if kind=='tar' and rel=='manifest.in':return
        parts=rel.split('/')
        require(parts and all(p not in ('','.','..') and not os.path.isreserved(p) and not re.search(r'[\\:\x00-\x1f]',p) for p in parts))
        dest=root.joinpath(*parts)
        count+=1;total+=size
        if count%100==0:guard()
        require(count<95000 and total<2500000000 and 0<=size<=650000000)
        dest.parent.mkdir(parents=True,exist_ok=True)
        with src() as f,dest.open('xb') as out:shutil.copyfileobj(f,out,262144)
        require(dest.stat().st_size==size)
    if kind=='zip':
        with zipfile.ZipFile(archive) as z:
            for item in z.infolist():
                if item.is_dir():continue
                require(not stat.S_ISLNK(item.external_attr>>16))
                copy(item.filename,item.file_size,lambda:z.open(item))
    else:
        with tarfile.open(archive,'r|*') as z:
            for it in z:
                if it.isdir():continue
                if not it.name.startswith(prefix+'/'):continue
                require(it.isfile())
                copy(it.name,it.size,lambda:z.extractfile(it))
    require(count>0,'ไม่พบโครงสร้างชุดภาษาที่คาดไว้ · '+prefix)

def inventory(root):
    h=hashlib.sha256()
    for parent,dirs,files in os.walk(root):
        dirs.sort();dirs_set=set(dirs)
        for name in sorted(dirs+files):
            p=Path(parent)/name
            s=p.lstat()
            require(not s.st_file_attributes&stat.FILE_ATTRIBUTE_REPARSE_POINT)
            if name in dirs_set:continue
            rel=p.relative_to(root).as_posix()
            h.update(rel.encode()+b'\0'+str(s.st_size).encode()+b'\0'+str(s.st_mtime_ns).encode()+b'\n')
    return h.hexdigest()

def find_tool(root,cmd):
    require(match(ID,cmd) and not os.path.isreserved(cmd))
    for sub in ['bin','', 'mingw64/bin']:
        f=root/sub/(cmd+'.exe')
        if f.is_file() and projects.safe(f):return f
    candidates=sorted({p.stem for sub in ['bin','', 'mingw64/bin'] for p in (root/sub).glob('*.exe')
                       if match(ID,p.stem) and projects.safe(p)})[:16]
    raise repo.Ineligible('ยังไม่พบ '+cmd+' ในชุดภาษา Windows นี้ · available executables: '+', '.join(candidates))

def current(name):
    require(match(SLUG,name))
    path=folder()/(name+'.json')
    if not path.exists():return None
    require(projects.safe(path) and path.stat().st_size<32000)
    info=json.loads(path.read_text(encoding='utf8'))
    require(info['name']==name and match(ID,info['version']) and info['folder']==name+'-'+checksum(info['archives'])[:16])
    root=folder()/info['folder']
    require(projects.safe(root) and root.is_dir())
    return root,info

def install(name,guard,report,check=False):
    with LOCK:
        guard()
        installed=current(name)
        if installed:return installed
        if check:raise repo.NoProduct('ยังไม่มี '+name+' บน Windows')
        version,parts=releases(name,guard)
        require(match(ID,version))
        archives=[{'url':p[0],'digest':p[1]} for p in parts]
        filename=name+'-'+checksum(archives)[:16]
        base=folder(True)
        path=base/filename
        require(not os.path.lexists(path),'พบโฟลเดอร์ชุดภาษาเดิมที่ตรวจสอบไม่ได้')
        report('กำลังติดตั้ง '+name+' '+version+' สำหรับบัญชี Windows นี้')
        with tempfile.TemporaryDirectory(prefix='stage-',dir=base) as tmp:
            root=Path(tmp)/'kit';root.mkdir()
            # Only public SDK content is readable by AppContainers. No write access to the kit.
            grant=setup.child([setup.system32()/'icacls.exe',root,'/grant','*S-1-15-2-1:(OI)(CI)(RX)'],15,capture_output=True)
            require(grant.returncode==0,'ตั้งสิทธิ์อ่านชุดพัฒนาไม่ได้')
            for i,(url,digest,kind,prefix) in enumerate(parts):
                artifact=Path(tmp)/str(i)
                fetch(url,guard,artifact,digest)
                report('ตรวจรหัสไฟล์ผ่าน · '+name+' '+str(i+1)+'/'+str(len(parts)))
                unpack(artifact,root,kind,prefix,guard)
            info=dict(name=name,folder=filename,version=version,archives=archives,inventory=inventory(root))
            receipt=Path(tmp)/'receipt'
            receipt.write_text(json.dumps(info),encoding='utf8')
            guard()
            root.rename(path)
            receipt.rename(base/(name+'.json'))
        return path,info

def java_home():
    base=Path(os.environ.get('ProgramW6432','C:/Program Files'))/'Eclipse Adoptium'
    for root in sorted(base.glob('jdk-21.*-hotspot'),reverse=True):
        if not projects.safe(root) or not match(ID,root.name):continue
        try:
            signatures=[setup.signature(find_tool(root,n)) for n in ['java','javac']]
            if all('Eclipse Foundation' in s['signer'] for s in signatures):return root
        except repo.WindowsError:continue

def verify(root,info):
    require(inventory(root)==info['inventory'],'โครงสร้างชุดคอมไพเลอร์เปลี่ยนหลังติดตั้ง')

def provision(name,cmd,guard,report,check):
    if name=='jdk':
        java=java_home()
        if java:return java,dict(name=name,version=java.name,registered=True)
    if name=='golang':name='go'
    root,info=install(name,guard,report,check)
    verify(root,info)
    if cmd:find_tool(root,cmd)
    return root,dict(name=name,version=info['version'],release=checksum(info))

def stream_examples(name,guard):
    """Extract only short stream API calls from the installed SDK, never comments, paths or commands."""
    if not match(SLUG,name):return []
    guard()
    saved=current(name)
    if not saved:return []
    root,info=saved
    verify(root,info)
    calls=set()
    sample=re.compile(rb'(?i)\b[\w.]*?(?:copy|transfer|readall|writeall|read_to_end)[\w.]*\([\w.]*std(?:in|out)(?:,\s*[\w.]*std(?:in|out))?\)')
    budget=24000000
    for sub in ('examples','samples','src'):
        candidates=sorted((root/sub).rglob('*.'+name),key=lambda p:(len(p.parts),len(p.name)))
        for i,file in enumerate(candidates):
            if i%50==0:guard()
            if not file.is_file() or file.stat().st_size>160000 or not projects.safe(file):continue
            data=file.read_bytes()
            budget-=len(data)
            for call in sample.findall(data):
                if len(call)<110:calls.add(call.decode('ascii'))
            if any('stdin' in x.lower() and 'stdout' in x.lower() for x in calls) or budget<=0:
                paired=[x for x in calls if 'stdin' in x.lower() and 'stdout' in x.lower()]
                return sorted(paired or calls,key=lambda x:(len(x),x))[:4]
    return sorted(calls)[:4]

def locate(proof):
    name=proof['name']
    if name=='jdk' and proof.get('registered'):
        require(match(r'jdk-21\.[\w.-]{1,50}-hotspot',proof['version']))
        root=Path(os.environ.get('ProgramW6432','C:/Program Files'))/'Eclipse Adoptium'/proof['version']
        require(projects.safe(root))
        return root
    installed=current(name)
    require(installed,'ไม่พบชุดพัฒนาบน Windows ที่ตรวจไว้')
    root,info=installed
    require(checksum(info)==proof['release'])
    return root
