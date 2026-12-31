"""Job-facing Windows package acquisition and persistent, independently rechecked receipts."""
from __future__ import annotations
import hashlib,json,os,re,tempfile,time
from pathlib import Path
import dotnet_tools as clr,choose_tool,projects,work,winrepo as repo,native_setup as setup,runtime_archive

LANGREQ=r'(?:คอมไพเลอร์(?:ภาษา)?|compiler|ภาษา(?:โปรแกรม)?|ตัวรัน(?:ภาษา)?|รันไทม์(?:ภาษา)?|runtime(?:\s+for)?)'
ORDER=re.compile(r'^(?:ช่วย|ขอ|ลอง|รบกวน)?\s*(?:ติดตั้ง|หา|ค้นหา|ลง|ดาวน์โหลด|ตรวจสอบ|ตรวจ|เช็ก|เตรียม|จัดหา)\s*'+LANGREQ,re.I)
ALIASES={'ซีชาร์ป':'C#','เบสิกดอตเน็ต':'VBNet','ไพทอน':'Python','ไพธอน':'Python','จาวาสคริปต์':'JavaScript','เอสคิวแอล':'SQL','ลูอา':'Lua','รูบี':'Ruby','รูบี้':'Ruby','เพิร์ล':'Perl','พีเอชพี':'PHP','จูเลีย':'Julia','ไทป์สคริปต์':'TypeScript',
         'ซีพลัสพลัส':'C++','ซีบวกบวก':'C++','โกแลง':'Go','รัสต์':'Rust','จาวา':'Java','ดาร์ต':'Dart','โหนดเจเอส':'Node.js'}
def whole_machine(brief):
    if re.search(r'(?:อย่า|ห้าม|ไม่(?:ต้อง|ให้|เอา|อยาก)?)\s*(?:ลง|ติดตั้ง)?\s*(?:สำหรับ)?(?:ทั้งเครื่อง|ทุกบัญชี)|เฉพาะบัญชี',brief):return False
    return bool(re.search(r'(?:ลง|ติดตั้ง|ใช้|สำหรับ|ให้|บน)(?:โปรแกรม|ภาษา|แอป|ฟรี|กับ|สำหรับ|ให้|ทุกคนใน|\s|[A-Za-z0-9+_.-]){0,80}(?:ทั้งเครื่อง|ทุกบัญชี)',brief))
def request(brief):
    return bool(ORDER.search(brief) or clr.LIB_ORDER.search(brief) or repo.SCOPE.search(brief)) and not re.search(repo.NEGATIVE,brief,re.I)

def product(brief):
    subject=re.sub(choose_tool.REQUEST,'',brief,count=1,flags=re.I)
    if order:=ORDER.match(brief):subject=brief[order.end():].lstrip()
    subject=re.sub(r'^(?:ช่วย|ขอ|ลอง|รบกวน)?\s*(?:ติดตั้ง|ค้นหา|หา|ลง|ดาวน์โหลด|ตรวจสอบ|ตรวจ|เช็ก|เตรียม|จัดหา|โหลด)\s*(?:ให้|ตัว)?','',subject)
    subject=re.sub(r'^\s*(?:(?:ฟรี|ชื่อว่า|ชื่อ|โอเพนซอร์ส|ตัว|แบบฟรี|โปรแกรม|แพ็กเกจ|แอป|'+LANGREQ+r')\s*)+','',subject,flags=re.I)
    for thai,code in sorted(ALIASES.items(),key=lambda pair:-len(pair[0])):
        if subject.startswith(thai):return code
    m=re.match(r'[\s“"]*([a-zA-Z0-9][a-zA-Z0-9+#._ -]{0,57})',subject)
    if not m:return ''
    name=re.split(r'\s+(?:on|for|from|windows|free|version)\b',m[1].strip(),maxsplit=1,flags=re.I)[0].strip(' .')
    if not name or name.lower() in choose_tool.STOP|choose_tool.COMMON:return ''
    return name

def label(item):
    return re.sub(r'\s+v?\d+(?:\.\d+)*$','',item['name'],flags=re.I)
def matches(name,item):
    return bool(name and (item['id'].lower()==name.lower() or repo.normalized(name) in (repo.normalized(item['name']),repo.normalized(label(item)))))
def encode(payload):return json.dumps(payload,sort_keys=True,separators=(',',':'),ensure_ascii=False)
def digest(payload):return hashlib.sha256(encode(payload).encode()).hexdigest()
def receipt_path(package):
    if not repo.safe_id(package):raise repo.Ineligible('ยืนยันรหัสโปรแกรมไม่ได้')
    return setup.receipts()/(package+'.json')

def write(record):
    path=receipt_path(record['item']['id'])
    for p in (path,path.with_suffix('.json.partial')):
        if os.path.lexists(p) and (not p.is_file() or not projects.safe(p) or p.stat().st_nlink!=1):
            raise setup.SetupError('แฟ้มหลักฐานการติดตั้งมีทางลัด')
    work.atomic(path,encode(record))

def load(package):
    path=receipt_path(package)
    if not os.path.lexists(path):return None
    try:
        if not projects.safe(path) or not path.is_file() or path.stat().st_size>1000000:raise ValueError()
        r=json.loads(path.read_text(encoding='utf8'))
        item=r['item']
        if (item['id']!=package or not repo.license_ok(item['license']) or item['kind'] not in repo.KIND
            or not re.fullmatch('[0-9a-f]{64}',item['sha256']) or not r['signer'] or not r['certificate']
            or r['proof']['relation'] not in ('installer-link','publisher-site','publisher-hash')):raise ValueError()
        repo.args_for(item)
        repo.official_url(item['url'])
        repo.official_url(r['proof']['page'])
        return r
    except (ValueError,KeyError,TypeError,AttributeError,OSError,RecursionError) as exc:
        raise setup.SetupError('หลักฐานของโปรแกรมบน Windows เดิมผิดรูปแบบ จึงไม่ลงซ้ำ') from exc

def find_local(name):
    if not name:return None
    folder=setup.receipts()
    if folder.is_dir():
        for p in folder.glob('*.json'):
            if not repo.safe_id(p.stem):continue
            record=load(p.stem)
            if record and matches(name,record['item']):return record

def update_verified(record):
    if 'verified' not in record:
        record=setup.complete(record)
        write(record)
    setup.verify(record)
    return record

class WindowsApps:
    def __init__(self,o):
        self.o=o
        o.sql("""CREATE TABLE IF NOT EXISTS windows_apps(
           package TEXT PRIMARY KEY COLLATE NOCASE, record TEXT NOT NULL, digest TEXT NOT NULL,
           enabled INTEGER DEFAULT 1, employee TEXT, job INTEGER, stamp INTEGER)""")

    def discover(self):
        """Share verified native programs across office profiles in the same Windows account."""
        if os.name!='nt' or not self.allowed():return
        try:folder=setup.receipts()
        except (OSError,repo.WindowsError):return
        if not folder.is_dir():return
        for path in list(folder.glob('*.json'))[:160]:
            if not repo.safe_id(path.stem) or self.o.sql('SELECT 1 FROM windows_apps WHERE package=?',path.stem):continue
            try:
                record=load(path.stem)
                if record and 'verified' in record:
                    setup.verify(record)
                    self.remember(record,'Windows',0)
            except (OSError,ValueError,TypeError,KeyError,repo.WindowsError):continue

    def allowed(self):
        p=self.o.profile()
        return p.get('auto_tools',True) is True and p.get('windows_auto',True) is True

    def check(self,guard,package=None):
        guard()
        if not self.allowed():raise repo.WindowsError('ปิดการใช้โปรแกรม Windows อัตโนมัติอยู่')
        if package and self.o.sql('SELECT 1 FROM windows_apps WHERE package=? AND enabled=0',package):
            raise repo.WindowsError('เจ้าของให้หยุดใช้โปรแกรมนี้อยู่')

    def status(self):
        items=[]
        for row in self.o.sql('SELECT package,record,enabled,employee FROM windows_apps ORDER BY stamp DESC'):
            r=json.loads(row['record'])
            item=r['item']
            items.append(dict(id=row['package'],name=label(item),version=item['version'],license=item['license'],
                          publisher=item['publisher'],source=r['proof']['page'],employee=row['employee'],
                          enabled=bool(row['enabled']),commands=r['meta']['commands'],private=bool(r.get('private')),scope=item.get('scope','user')))
        return items

    def enable(self,name,yes):
        ids=[item for item in self.status() if matches(name,item)]
        if not ids:return None
        if len(ids)>1:raise repo.WindowsError('พบหลายรุ่น ลองบอกชื่อพร้อมรหัสโปรแกรม')
        chosen=ids[0]
        self.o.sql('UPDATE windows_apps SET enabled=? WHERE package=?',int(yes),chosen['id'])
        return ('เปิดใช้ ' if yes else 'หยุดใช้ ')+chosen['name']+' ในออฟฟิศนี้แล้ว'

    def remember(self,record,who,job):
        item=record['item']
        self.o.sql("""INSERT INTO windows_apps(package,record,digest,employee,job,stamp) VALUES(?,?,?,?,?,?)
            ON CONFLICT(package) DO UPDATE SET record=excluded.record,digest=excluded.digest,
            employee=excluded.employee,job=excluded.job,stamp=excluded.stamp WHERE windows_apps.enabled=1""",
            item['id'],encode(record),digest(record),who,job,int(time.time()))

    def read(self,package,guard,expected=None):
        self.check(guard,package)
        rows=self.o.sql('SELECT record,digest FROM windows_apps WHERE package=? AND enabled=1',package)
        if not rows:raise repo.WindowsError('ยังไม่มีหลักฐานติดตั้งโปรแกรมนี้ในออฟฟิศ')
        rec=json.loads(rows[0]['record'])
        if (digest(rec)!=rows[0]['digest'] or (expected and expected!=rows[0]['digest']) or rec['item']['id']!=package):
            raise repo.WindowsError('รายละเอียดโปรแกรมเปลี่ยนไป กรุณาตรวจรุ่นใหม่')
        if rec.get('private'):runtime_archive.verify(self.o,rec)
        else:setup.verify(rec)
        return rec

    def ensure(self,need,who,job,guard,report,ask=None,*,name='',command='',check_only=False,preflight=None,machine=False):
        self.check(guard)
        def check():self.check(guard)
        if machine and (preflight or not whole_machine(need) or choose_tool.no_install(need)):
            raise repo.WindowsError('การติดตั้งทุกบัญชีต้องมาจากคำขอของเจ้าของงาน')
        if preflight and name:
            for row in self.status():
                if row.get('private') and matches(name,row):
                    r=self.read(row['id'],guard)
                    preflight(r['item'],r['meta'])
                    return r,False
        cached=None
        if name:
            cached=find_local(name)
            if cached:
                self.check(guard,cached['item']['id'])
                if machine and cached['item'].get('scope')!='machine':
                    raise setup.Existing('พบรุ่นที่ติดตั้งเฉพาะบัญชีแล้ว จึงไม่เปลี่ยนขอบเขตหรือลงทับ')
                if 'verified' in cached:
                    return self.use_known(cached,who,job,guard,preflight),False
        if check_only and not (name and cached):
            raise repo.NoProduct('ไม่พบหลักฐานโปรแกรมนี้ในคลัง Windows ของทีม ยังไม่ได้ติดตั้งเพิ่ม')
        # A named request, a language, a check and a machine-wide order must never be substituted.
        generic=bool(ask and not any((name,command,check_only,preflight,machine)))
        if name and cached:options=[cached['item']]
        else:
            try:options=repo.find(need,check,report,ask,name=name,command=command,check_page=not name,
                                  machine=machine,listing=generic)
            except repo.InterpreterArchive as archive:
                if not preflight or not name or not command or check_only:raise
                candidate=archive.item
                key=candidate['id']
                def valid():self.check(guard,key)
                with setup.exclusive(valid):
                    valid()
                    if self.o.sql('SELECT 1 FROM windows_apps WHERE package=?',key):
                        r=self.read(key,guard)
                        preflight(r['item'],r['meta'])
                        return r,False
                    r=runtime_archive.prepare(self.o,candidate,command,preflight,report,valid)
                    valid()
                    self.remember(r,who,job)
                    self.o.sql("INSERT INTO installations(job,employee,app,method,stamp,result,version) VALUES(?,?,?,?,?,'verified',?)",
                         job,who,key,'interpreter',int(time.time()),candidate['version'])
                    return r,True
        if not options:raise repo.NoProduct('ยังไม่พบโปรแกรมที่เหมาะกับงานนี้')
        candidates=list(options)
        # Do not hold the installation lock while asking the local model to select a new candidate.
        for attempt in range(3):
            check()
            item=repo.choose(need,check,ask,candidates) if generic else candidates[0]
            candidates=[other for other in candidates if other['id'].casefold()!=item['id'].casefold()]
            started=False
            def begin(record):
                nonlocal started
                started=True
                write(record)
            try:
                return self.acquire(item,who,job,guard,report,check_only,preflight,machine,begin)
            except (repo.Ineligible,setup.NotApplicable) as error:
                if not generic or started or not candidates or attempt==2:raise
                report('ข้าม '+item['name']+' · '+str(error)+' กำลังเลือกตัวอื่นที่ตรงงาน')
        raise repo.NoProduct('ยังไม่มีโปรแกรมที่ผ่านการตรวจ')

    def acquire(self,item,who,job,guard,report,check_only,preflight,machine,begin):
        if (item.get('scope')=='machine')!=machine:raise repo.WindowsError('ขอบเขตตัวติดตั้งไม่ตรงกับงานที่สั่ง')
        package=item['id']
        def active():self.check(guard,package)
        with setup.exclusive(active):
            active()
            cached=load(package)
            if cached:
                if machine and cached['item'].get('scope')!='machine':raise setup.Existing('พบรุ่นเฉพาะบัญชีแล้ว')
                return self.use_known(update_verified(cached),who,job,guard,preflight),False
            if check_only:raise repo.NoProduct('ไม่พบหลักฐานการติดตั้ง จึงยังไม่ใช้โปรแกรมนี้')
            report('กำลังตรวจหน้าเว็บผู้พัฒนา · '+item['name'])
            proof=item.pop('web_proof',None) or repo.publisher_page(item,active)
            setup.no_conflict(item,'')
            report('ดาวน์โหลดตัวติดตั้งจากผู้พัฒนา · '+item['name']+' '+item['version'])
            with tempfile.TemporaryDirectory(prefix='Zorju-Setup-') as tmp:
                program,meta=repo.download(item,Path(tmp),active)
                if preflight:preflight(item,meta)
                active()
                with self.o.lock:
                    sequence=self.o.db.execute("INSERT INTO installations(job,employee,app,method,stamp,result,version) VALUES(?,?,?,?,?,'starting',?)",
                            (job,who,package,'developer',int(time.time()),item['version'])).lastrowid
                status='failed'
                try:
                    record=setup.install(item,meta,program,proof,active,report,begin)
                    write(record)
                    setup.verify(record)
                    self.remember(record,who,job)
                    status='verified'
                    active()
                    return record,True
                finally:self.o.sql('UPDATE installations SET result=? WHERE id=?',status,sequence)

    def use_known(self,record,who,job,guard,preflight):
        package=record['item']['id']
        self.check(guard,package)
        if preflight:preflight(record['item'],record['meta'])
        setup.verify(record)
        self.remember(record,who,job)
        self.check(guard,package)
        return record

def produce(team,s,folder,who):
    apps=team.o.windows
    need=team.brief
    choose_tool.validate(need)
    name=product(need)
    machine=whole_machine(need)
    report=lambda msg:team.report(who,msg)
    ask=(lambda spec,data,limit:team.ask(who,spec,data,limit)) if team.model else None
    check=bool(re.search(choose_tool.CHECK,need))
    if clr.LIB_ORDER.match(need):
        import runtime_order
        if machine or (choose_tool.searching(need) and not check):raise repo.Ineligible('ไลบรารีใช้เฉพาะในออฟฟิศ ลองสั่ง เตรียมไลบรารี ตามด้วยชื่อ')
        return runtime_order.prepare(team,folder,who,'C#',check or choose_tool.no_install(need))
    if ORDER.search(need) and not machine and (not repo.SCOPE.search(need) or name.lower() in ('c#','csharp','vb.net','vbnet','visual basic','visual basic .net')) and (check or not choose_tool.searching(need)):
        import runtime_order
        return runtime_order.prepare(team,folder,who,name,check or choose_tool.no_install(need))
    if choose_tool.searching(need) and not check:
        if not apps.o.profile().get('auto_tools',True):raise repo.WindowsError('เจ้าของปิดการค้นโปรแกรมอัตโนมัติอยู่')
        try:matches=repo.find(need,team.guard,report,ask,name=name,listing=True,machine=machine)
        except repo.InterpreterArchive as e:
            if not ORDER.search(need) or machine or repo.SCOPE.search(need):raise
            matches=[e.item]
        available=[]
        for item in matches:
            try:proof=repo.publisher_page(item,team.guard)
            except repo.Ineligible:continue
            available.append(item|proof)
        if not available:raise repo.NoProduct('ยังไม่พบลิงก์ที่ตรงกับเว็บไซต์ของผู้พัฒนา')
        msg='เจอโปรแกรม Windows ฟรี '+str(len(available))+' รายการ ยังไม่ได้ติดตั้ง'
        body=[msg]
        for item in available:
            body+=['',item['name']+' '+item['version']+' · '+item['publisher']+' · '+item['license'],item['page']]
            if item['kind']=='portable (zip)':body.append('ตัวรันแบบ ZIP สำหรับใช้ในพื้นที่แยกเท่านั้น')
        proof=dict(mode='windows-search',matches=available)
    else:
        record,new=apps.ensure(need,who,team.j['id'],team.guard,report,ask,name=name,check_only=check or choose_tool.no_install(need),machine=machine)
        item=record['item']
        action='ติดตั้งให้ทุกบัญชี Windows แล้ว' if item.get('scope')=='machine' else 'ติดตั้งในบัญชี Windows แล้ว'
        msg=(action if new else 'ตรวจพบโปรแกรมเดิมใน Windows')+' · '+item['name']+' '+item['version']
        body=[msg,'ผู้พัฒนา '+item['publisher'],'สิทธิ์ใช้งาน '+item['license'],record['proof']['page'],
              'ดาวน์โหลดจาก '+item['url'],'ลงนามโดย '+record['signer'],'ตรวจไฟล์ SHA-256 '+item['sha256'],
              'Windows ลงทะเบียนเป็น '+record['display'],'ถอนการติดตั้งได้จากการตั้งค่า Windows ในแอปที่ติดตั้ง']
        proof=dict(mode='windows-verified',app=item['id'],version=item['version'],record=digest(record),new=new)
    team.guard()
    result=work.atomic(folder/'windows-program.txt','\n'.join(body))
    work.atomic(folder/'tool-use.json',encode(dict(proof,tool=s['tool'],hash=repo.filehash(result))))
    return result,msg

def review(team,s,path,proof):
    if s['tool']!='install' or proof.get('tool')!='install':raise repo.WindowsError('หลักฐานไม่ตรงชนิดงาน')
    if proof['mode']=='windows-search':
        rows=proof.get('matches')
        if not rows or any(not repo.license_ok(x['license']) or x['page'] not in path.read_text(encoding='utf8') for x in rows):
            raise repo.WindowsError('ข้อมูลโปรแกรมไม่ครบ')
        return dict(ok=True,proof='ตรวจใบอนุญาตและเว็บไซต์ผู้พัฒนาแล้ว ยังไม่ได้ติดตั้ง')
    rec=team.o.windows.read(proof['app'],team.guard,proof['record'])
    if rec['item']['version']!=proof['version']:raise repo.WindowsError('เวอร์ชันที่ใช้งานเปลี่ยนไป')
    return dict(ok=True,proof='ทวนเวอร์ชัน ทะเบียน Windows และรหัสไฟล์หลังติดตั้งแล้ว')
