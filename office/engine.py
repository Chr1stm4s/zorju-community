"""Single office process shared by the two Windows shells, JSON lines over private pipes."""
import json, sys, os, time, sqlite3, re, threading, traceback, base64, math, hashlib
from pathlib import Path
from contextlib import contextmanager
from datetime import datetime
import work, projects, brain, crew, forge, sites, packages, teams, webprofiles, cabinet, windows_apps

HOME=Path(os.getenv('LOCALAPPDATA',str(Path.home()))) / 'Zorju' / 'Office'
def encode(x): return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def compact(s): return re.sub(r'[\s,.!?ฯๆ，。]+','',s).casefold()
def summary(x):
    parts=re.split(r'[\n.!?]+',x)
    return ' · '.join(v.strip() for v in parts if v.strip())[:160]

import rehearsal,habitat,maker,life,atelier,model_store,handoff,sheets,forms,activity_view

class Office:
    def __init__(self,path,emit):
        path.mkdir(parents=True, exist_ok=True)
        self.root=path.resolve()
        self.output=self.root/'ผลงาน'
        self.output.mkdir(exist_ok=True)
        self.emit=emit
        self.model_store=model_store.Manager(self)
        self.stylist=atelier.Stylist(self)
        self.life=life.Life(self)
        self.studio=rehearsal.Studio(self)
        self.maker=maker.Maker(self)
        self.habitat=habitat.Habitat(self)
        self.lock=threading.RLock()
        self.db=sqlite3.connect(path/'office.db',check_same_thread=False,isolation_level=None)
        self.db.row_factory=sqlite3.Row
        self.db.executescript("""
          PRAGMA journal_mode=WAL;
          PRAGMA secure_delete=ON;
          PRAGMA busy_timeout=4000;
          CREATE TABLE IF NOT EXISTS prefs(k TEXT PRIMARY KEY,v TEXT);
          CREATE TABLE IF NOT EXISTS people(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT UNIQUE,skill TEXT,look TEXT);
          CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY AUTOINCREMENT,staff TEXT,brief TEXT,kind TEXT,
              state TEXT,detail TEXT,rev INTEGER DEFAULT 1,file TEXT DEFAULT '',priority INTEGER,created REAL);
          CREATE TABLE IF NOT EXISTS lines(id INTEGER PRIMARY KEY AUTOINCREMENT,stamp TEXT,who TEXT,pair TEXT,
              body TEXT,summary TEXT,scope TEXT,turn INTEGER);
          CREATE INDEX IF NOT EXISTS jobs_kind_state ON jobs(kind,state);
          CREATE TABLE IF NOT EXISTS assignments(day TEXT,body TEXT,stamp TEXT,PRIMARY KEY(day,body));
        """)
        if 'origin' not in {row[1] for row in self.db.execute('PRAGMA table_info(jobs)')}:
            self.db.execute('ALTER TABLE jobs ADD COLUMN origin INTEGER DEFAULT 0')
        if 'desk' not in {r[1] for r in self.db.execute('PRAGMA table_info(people)')}:
            self.db.execute("ALTER TABLE people ADD COLUMN desk TEXT DEFAULT ''")
        for field in ('model','avatar'):
            if field not in {r[1] for r in self.db.execute('PRAGMA table_info(people)')}:
                self.db.execute("ALTER TABLE people ADD COLUMN "+field+" TEXT DEFAULT ''")
        for col in ['auto','answered']:
            if col not in {r[1] for r in self.db.execute('PRAGMA table_info(jobs)')}:
                self.db.execute('ALTER TABLE jobs ADD COLUMN '+col+' INTEGER DEFAULT 0')
        self.db.execute("UPDATE jobs SET state='queue',detail='ตรวจงานค้างก่อนทำต่อ' WHERE state='run'")
        self.sql("UPDATE jobs SET state='queue' WHERE state='deferred'")
        self.defer={}
        self.focus=''
        self.until=0
        self.last_seen=0
        self.stop=threading.Event()
        self.wake=threading.Event()
        self.voices=None
        self.available=[]
        self.quick=threading.Thread(target=self.notes,daemon=True)
        self.worker=threading.Thread(target=self.loop,daemon=True)
        self.current=0
        self.helpers={}
        self.listen=''
        self.privacy=0
        self.confirm=None
        self.roster=crew.Roster(self)
        self.shelf=forge.Shelf(self)
        sites.setup(self)
        self.rack=packages.Rack(self)
        self.cabinet=cabinet.Cabinet(self)
        self.windows=windows_apps.WindowsApps(self)
        self.profiles=webprofiles.Profiles(self)

    def sql(self,query,*args):
        with self.lock: return [dict(r) for r in self.db.execute(query,args)]
    def get(self,k,default=None):
        rows=self.sql('SELECT v FROM prefs WHERE k=?',k)
        return json.loads(rows[0]['v']) if rows else default
    def set(self,k,value):
        self.sql('INSERT OR REPLACE INTO prefs VALUES(?,?)',k,encode(value))
    def people(self): return self.sql("SELECT * FROM people ORDER BY id")
    def jobs(self): return self.sql("SELECT * FROM jobs ORDER BY id DESC LIMIT 100")
    def profile(self): return self.get('profile',{})
    def state(self):
        with self.lock:
            self._state()

    def _state(self):
        built=self.shelf.catalog()
        free=self.cabinet.status()
        native=self.windows.status()
        labels=([t['name'] for t in built[:12]]+[s['name'] for s in self.profile().get('sites',[])]+
                [t['name'] for t in free[:12]]+[t['name'] for t in native[:12]])
        hints=' '.join(labels)[:220]
        if self.get('hints','')!=hints:self.set('hints',hints)
        self.emit('state',prefs=self.profile(),people=self.people(),
            workload=dict(recommended=self.roster.recommended,activeLimit=crew.capacity(self),machine=self.roster.spec),
            decor=self.habitat.status(),objects={k:dict(v,use=habitat.action(v)) for k,v in self.get('objects',{}).items()},deskArt=self.get('deskArt',{}),
            floorPlan=self.get('floorPlan',{}),atmosphere=self.get('atmosphere',{}),dressModes=self.get('dressModes',{}),
            roomStyle=self.get('roomStyle'),wardrobe=self.get('wardrobe',{}),stylist=atelier.smallest(self.available),crew=self.roster.view(),tools=built,packages=self.rack.status(),free_tools=free,windows_apps=native,form=self.get('last_form'),jobs=[
            {k:v for k,v in j.items() if k not in ('brief','file')}|{'hasFile':bool(j['file'])} for j in self.jobs()],
            enrolled=bool(self.get('voice')),models=self.available,folder=str(self.output),focus=self.focus,
            helpers=list(self.helpers.values()))
    def line(self,who,body,scope='team',note=''):
        self.sql("INSERT INTO lines(stamp,who,pair,body,summary,scope,turn) VALUES(?,?,?,?,?,?,?)",
                 datetime.now().isoformat(timespec='seconds'),who,self.focus,body,note,scope,self.current)
    def reply(self,text,spoken=True,scope='team',who=None,remember=True):
        name=who or self.focus or 'Zorju'
        if remember: self.line(name,text,scope)
        if spoken and remember and self.profile().get('mic'): self.until=time.monotonic()+55
        self.emit('say',name=name,text=text,speak=bool(spoken and self.profile().get('talk')))
    def recruit(self,m):
        """Create the office and its first employee in a single local transaction."""
        with self.lock:
            p=self.profile()
            first=not self.people()
            title=str(m.get('office','')).strip() if first else p.get('office','Zorju')
            name=str(m.get('name','')).strip()
            skill=str(m.get('skill','')).strip()
            model=str(m.get('model',''))
            error=lambda text:self.emit('recruitError',text=text)
            if not (1<=len(title)<=32) or not title.isprintable():
                return error('ตั้งชื่อออฟฟิศไม่เกิน 32 ตัวอักษร')
            if not re.fullmatch(r'[\w\u0E00-\u0E7F -]{1,20}',name) or not any(c.isalnum() for c in name):
                return error('ใช้ชื่อเล่นที่เรียกได้ ไม่เกิน 20 ตัวอักษร')
            reserved={'ทุกคน','zorju','ซอร์จู','ซอร์จู๋','ซอจู','ซอร์จุ',p.get('owner','คุณ').casefold()}
            if name.casefold() in reserved or any(row['name'].casefold()==name.casefold() for row in self.people()):
                return error('ชื่อนี้มีคนใช้แล้ว ลองเปลี่ยนชื่อเล่นอีกครั้ง')
            if len(skill)>120 or not skill.isprintable():return error('บอกความถนัดสั้น ๆ ไม่เกิน 120 ตัวอักษร')
            if m.get('compute')!='local':return error('ตอนนี้ใช้พลังประมวลผลในเครื่องได้เท่านั้น')
            if (model not in self.available if model else bool(self.available)):
                return error('เลือกสมองที่มีอยู่ในเครื่อง หรือค้นหาโมเดลอีกครั้ง')
            if str(m.get('avatar')) not in ('0','1','2','3') or str(m.get('look')) not in tuple('01234567'):
                return error('เลือกตัวละครและสีเสื้ออีกครั้ง')
            if not first and m.get('initial'):return error('ออฟฟิศนี้มีพนักงานแล้ว')
            desk='auto'
            if any(k in m and not atelier.valid(kind,m[k]) for k,kind in [('roomStyle','room'),('costume','person')]):
                return error('เลือกสไตล์ใหม่อีกครั้ง')
            if m.get('mode','manual') not in life.MOODS:return error('เลือกบุคลิกใหม่')
            self.db.execute('SAVEPOINT recruit')
            try:
                if first:
                    if not p:p=dict(owner='คุณ',intro='',mic=False,talk=True,roots='',install=False,parallel='auto')
                    self.set('profile',dict(p,office=title,model=model,compute='local'))
                self.sql('INSERT INTO people(name,skill,look,desk,model,avatar) VALUES(?,?,?,?,?,?)',
                         name,skill,str(m['look']),desk,model,str(m['avatar']))
                if 'mode' in m:life.mood(self,self.people()[-1]['id'],m['mode'])
                if first and 'roomStyle' in m:atelier.remember(self,'room',m['roomStyle'])
                if 'costume' in m:atelier.remember(self,'person',m['costume'],self.people()[-1]['id'])
                self.set('names',' '.join(row['name'] for row in self.people()))
                self.db.execute('RELEASE recruit')
            except Exception:
                self.db.execute('ROLLBACK TO recruit')
                self.db.execute('RELEASE recruit')
                raise
            self.focus=name
            self.until=time.monotonic()+60
            self.state()
            self.emit('recruited',name=name)

    def hire(self,name,skill=''):
        name=name.strip(' .,ๆ')
        if not name or len(name)>20 or not re.fullmatch(r'[\w\u0E00-\u0E7F -]+',name) or name in ['ทุกคน','Zorju',self.profile().get('owner')]:
            return self.reply('ขอชื่อเล่นสั้น ๆ ที่ไม่ซ้ำกับเจ้าของหรือชื่อทีม')
        if self.sql('SELECT id FROM people WHERE name=?',name):
            return self.reply('มี '+name+' ในทีมแล้ว')
        style=next((i for i,color in enumerate(['เขียว','น้ำเงิน','ส้ม','ม่วง','เหลือง','แดง','ฟ้า','ชมพู']) if color in skill),len(self.people())%8)
        desk='auto'
        self.sql('INSERT INTO people(name,skill,look,desk) VALUES(?,?,?,?)',name,skill[:120],str(style),desk)
        self.set('names',' '.join(p['name'] for p in self.people()))
        self.focus=name
        self.until=time.monotonic()+60
        self.state()
        self.reply('สวัสดี '+self.profile()['owner']+' พร้อมรับงานแล้ว')
    def configure(self,m):
        with self.lock:return self._configure(m)

    def _configure(self,m):
        if m.get('compute','local')!='local':return self.emit('settingsError',text='Subscription ยังไม่เปิดให้ใช้งาน')
        if not m.get('owner','').strip(): return
        p={key:str(m.get(key,'')).strip()[:size] for key,size in [('owner',26),('intro',320),('model',90)]}
        p.update(office=str(m.get('office',self.profile().get('office','Zorju'))).strip()[:32] or 'Zorju',compute='local')
        p.update(install=m.get('install') is True,talk=bool(m.get('talk')),mic=bool(m.get('mic')),roots=str(m.get('roots',''))[:3000])
        if p['model'] not in self.available: p['model']=self.available[0] if self.available else ''
        p['parallel']=crew.preference(m.get('parallel',self.profile().get('parallel')))
        p['auto_tools']=m.get('auto_tools',self.profile().get('auto_tools',True)) is True
        p['desktop_input']=m.get('desktop_input',self.profile().get('desktop_input',True)) is True
        p['window_vision']=m.get('window_vision',self.profile().get('window_vision',True)) is True
        p['desktop_control']=m.get('desktop_control',self.profile().get('desktop_control',True)) is True
        p['windows_auto']=m.get('windows_auto',self.profile().get('windows_auto',True)) is True
        p['portable']=m.get('portable',self.profile().get('portable')) is True
        enabled=m.get('windows',self.profile().get('windows',[]))
        p['windows']=[key for key in ('jq','pandoc','rg') if isinstance(enabled,list) and key in enabled]
        p['web_read']=m.get('web_read',self.profile().get('web_read',True)) is True
        try:
            rows=m.get('sites',self.profile().get('sites',[]))
            if not isinstance(rows,list):raise sites.WebError('ตรวจเว็บไซต์ที่ตั้งค่าไว้')
            p['sites']=sites.clean_sites(rows,[p['name'] for p in self.people()])
        except sites.WebError as exc:
            self.emit('settingsError',text=str(exc))
            return self.reply(str(exc),remember=False)
        brains=m.get('brains',{})
        if not isinstance(brains,dict):return self.emit('settingsError',text='เลือกสมองใหม่อีกครั้ง')
        for person in self.people():
            choice=brains.get(str(person['id']),person['model'])
            if choice and choice!=person['model'] and choice not in self.available:
                return self.emit('settingsError',text='ไม่พบสมองที่เลือกในเครื่อง')
        for person in self.people():
            key=str(person['id'])
            if key in brains:self.sql('UPDATE people SET model=? WHERE id=?',brains[key],person['id'])
        self.set('profile',p)
        if not self.people() and m.get('first','').strip(): self.hire(m['first'])
        self.state()
    def recall(self,query='',who=None):
        agent=who or self.focus
        rows=self.sql("SELECT * FROM lines WHERE scope='team' OR (scope='personal' AND pair=?) ORDER BY id DESC LIMIT 500",agent)
        return [row for row in rows if row['summary'] and compact(query) in compact(row['body'])]

    def forget(self,key):
        q=compact(key)
        if q in ('เรื่องนี้ไปนะ','เรื่องนี้','นี้','เมื่อกี้','ที่เพิ่งบอก'):q=''
        rows=self.sql("SELECT * FROM lines WHERE scope!='forgot' AND turn<>? ORDER BY id DESC",self.current)
        hits=[r for r in rows if q and q in compact(r['body'])]
        if not q:
            hit=next((r for r in rows if r['who']=='owner' and r['summary']),None)
            if hit: hits=[hit]
        turns={r['turn'] for r in hits}
        turns.add(self.current)
        with self.lock,self.db:
            self.db.execute('BEGIN IMMEDIATE')
            self.db.executemany("UPDATE lines SET summary='',scope='forgot' WHERE turn=?",[(i,) for i in turns])
            self.privacy+=1
            self.set('shown-form',{})
            self.sql("DELETE FROM prefs WHERE k LIKE 'team/%' AND EXISTS (SELECT 1 FROM jobs WHERE state NOT IN ('done','cancel') AND k='team/'||id||'/'||rev)")
            prof=self.profile()
            if q and q in compact(prof.get('intro','')):
                prof['intro']=''
                self.set('profile',prof)
        self.reply('ทีมจะไม่ใช้เรื่องนี้แล้ว ประวัติยังอยู่ในแฟ้มส่วนตัว' if hits else 'ยังไม่พบข้อความที่ตรง ลองระบุคำที่เคยพูดอีกครั้ง',remember=False)
    def purge(self,key):
        self.sql("UPDATE lines SET scope='forgot',summary='' WHERE turn=?",self.current)
        if not key: return self.reply('บอกคำที่ต้องการลบจากประวัติด้วยนะ',remember=False)
        hits={r['turn'] for r in self.sql('SELECT * FROM lines') if compact(key) in compact(r['body']) and r['turn']!=self.current}
        if not hits:return self.reply('ไม่พบประวัติที่ระบุ',remember=False)
        self.confirm=(time.monotonic()+30,hits|{self.current})
        self.reply('พบ '+str(len(hits))+' ช่วงสนทนา หากจะลบทั้งช่วง ให้พูดว่า ยืนยันลบประวัติ ภายในสามสิบวินาที',remember=False)
    def archive(self):
        rows=self.sql('SELECT * FROM lines ORDER BY id DESC')
        owner=self.profile()['owner']
        self.emit('preview',kind='text',title='ประวัติส่วนตัว · เจ้าของเท่านั้น',body='\n\n'.join(
            f"{r['stamp'].replace('T',' ')}   {owner if r['who']=='owner' else r['who']}\n{r['body']}" for r in reversed(rows)) or 'ยังไม่มีบทสนทนา')
    @contextmanager
    def intake(self):
        """Publish a command only after all jobs, memberships and restart keys are durable."""
        with self.lock:
            previous=self.last_seen
            try:
                with self.db:
                    self.db.execute('BEGIN IMMEDIATE')
                    yield
            except BaseException:
                self.last_seen=previous
                raise
            self.state()
            self.wake.set()

    def assign(self,brief,kind=None,scheduled=False,group=None,staged=False):
        staff=self.people()
        if not staff: return self.reply('รับพนักงานก่อน ลองพูดว่า รับพนักงานชื่อมิน')
        if not kind and not re.search('^จด|^บันทึก',brief) and brain.data_board.requested(brief):kind='text'
        if not kind and not re.search('^จด|^บันทึก',brief):
            # Literal document and QR payloads can mention a URL or a second action.
            # Select the requested file type from the instruction, before its contents.
            header=re.split(r'จากข้อความ(?:ว่า)?|ข้อความว่า|เนื้อหาว่า',brief,maxsplit=1)
            literal=packages.classify(header[0]) if len(header)>1 else None
            preset=packages.classify(brief)
            if literal in ('word','qr') and not sites.classify(header[0],self.profile()):kind=literal
            elif preset in ('desktop','install','convert','qr','json','find_text'):kind=preset
            elif sites.classify(brief,self.profile()):kind='browse'
            elif preset:kind=preset
            else:kind=forge.classify(brief) or ('run_tool' if self.shelf.direct(brief) else None)
        if not kind:
            kind='text'
            for k,rx in [('note','^(จดบันทึก|จดโน้ต|จดว่า|บันทึกว่า|note)'),('web','(ทำ|เขียน|สร้าง|ออกแบบ).{0,8}(เว็บ|เว็บไซต์|เว็บไซต์|website|html)'),
                         ('movie','(ทำ|สร้าง|เจน|ผลิต|ตัดต่อ).{0,8}(หนัง|ภาพยนตร์|คลิป|วิดีโอ|วีดีโอ|วิดิโอ|video)'),('image','(วาด|สร้าง|ทำ|เจน|ออกแบบ).{0,6}(ภาพ|รูป|ปก|โปสเตอร์|โลโก้|image)')]:
                if re.search(rx,brief,re.I):kind=k;break
        busy=[j['staff'] for j in self.jobs() if j['state'] in ('run','queue')]
        skill={'recheck':'ตรวจ|ข้อมูล',**packages.MATCH,'browse':'เว็บ|ค้น|ข้อมูล','program':'โปรแกรม|โค้ด|เครื่องมือ','run_tool':'คำนวณ|ข้อมูล','movie':'หนัง|วิดีโอ|ตัดต่อ','web':'เว็บ|โค้ด','text':'เขียน|ข้อมูล','image':'ภาพ|วาด','note':'จด','chat':'คุย'}[kind]
        def cost(p): return 3*busy.count(p['name'])-int(bool(re.search(skill,p['skill'])))
        who=group[0] if group else self.focus if self.focus in [p['name'] for p in staff] else min(staff,key=cost)['name']
        priority=brain.priority(brief,kind,datetime.now())
        with self.lock:
            cur=self.db.execute("INSERT INTO jobs(staff,brief,kind,state,detail,priority,created,origin) VALUES(?,?,?,'queue',?,?,?,?)",
                                (who,brief,kind,'รอเริ่มงาน',priority,time.time(),self.current))
            self.last_seen=cur.lastrowid
            if scheduled and kind=='desktop':self.set('pilot-scheduled/'+str(self.last_seen),True)
            self.sql("UPDATE jobs SET auto=? WHERE id=?",int(bool(group) or self.focus not in [p['name'] for p in staff]),self.last_seen)
            if group:self.set('members/'+str(self.last_seen),group)
        if staged:return self.last_seen
        self.state()
        if kind!='chat':
            self.reply('รับงานแล้ว กำลัง'+('' if kind in ('desktop','install') else 'เตรียม')+dict(**packages.KINDS,recheck='ทวนผลจากต้นฉบับ',browse='เปิดเว็บและตรวจข้อมูล',program='เครื่องมือและชุดทดสอบ',run_tool='ข้อมูลให้เครื่องมือ',movie='หนัง',web='เว็บไซต์',image='ภาพ',note='บันทึก',text='เนื้อหา')[kind],spoken=not scheduled,who=who)
        self.wake.set()
    def job(self):
        jobs=self.jobs()
        jobs=[j for j in jobs if j['kind']!='chat']
        own=[j for j in jobs if j['staff']==self.focus or (j['id']==self.last_seen and self.focus in brain.read(self,j).get('bids',{}))]
        use=own or jobs
        return next((j for j in use if j['id']==self.last_seen),use[0] if use else None)

    def preview(self,j,board=False,play=False):
        if not j or not j['file']: return None if board else self.reply('ยังไม่มีตัวอย่างที่เปิดได้')
        f=(self.output/j['file']).resolve()
        if not f.is_relative_to(self.output) or not f.is_file(): return
        if f.suffix in ('.mp4','.png','.jpg'):
            if board:
                try:
                    seek=['-ss','0.55'] if f.suffix=='.mp4' else []
                    raw=work.run(['ffmpeg','-loglevel','error',*seek,'-i',str(f),'-frames:v','1','-vf','scale=320:-2','-f','image2pipe','-vcodec','mjpeg','-'])
                    self.emit('board',id=j['id'],body=base64.b64encode(raw).decode('ascii'),kind='image')
                except work.Blocked: pass
                return
            if f.stat().st_size>28_000_000:
                os.startfile(str(f))
                return
            kind='image' if f.suffix in ('.png','.jpg') else 'video'
            body=base64.b64encode(f.read_bytes()).decode('ascii')
        else:
            kind='text'
            if f.name=='Exports.zip' or (f.name.startswith('Zorju-')):
                import file_exports
                try:body=file_exports.preview(f)
                except Exception:
                    if not board:self.reply('ตรวจไฟล์ที่ส่งออกไม่ได้')
                    return
            elif f.suffix=='.zip':
                import office_pilot
                try:body=office_pilot.preview(f)
                except Exception:
                    if not board:self.reply('เปิดตัวอย่างชุดเอกสารไม่ได้ กรุณาตรวจไฟล์')
                    return
            elif f.suffix=='.xlsx':
                try:rows=sheets.preview(f)
                except Exception:
                    if not board:self.reply('เปิดตัวอย่าง Excel ไม่ได้ กรุณาตรวจไฟล์')
                    return
                if board:body=' · '.join(' '.join(r) for r in rows[:6])[:150]
                else:kind='csv';body=encode(rows)
            else:body=packages.word_text(f)[:50000] if f.suffix=='.docx' else f.read_text(encoding='utf8')[:50000]
            if not board and f.suffix=='.html':
                if f.name=='Dashboard.html' and f.stat().st_size<=2000000:body=f.read_text(encoding='utf8')
                import workshop
                if workshop.static(body):kind='web'
            if not board and f.suffix=='.csv':
                import csv,io
                body=encode(list(csv.reader(io.StringIO(body.lstrip('\ufeff'))))[:250])
                kind='csv'
            if board:
                self.emit('board',id=j['id'],body=body[:150],kind=kind)
                return
        self.emit('preview',kind=kind,play=play,title=j['staff']+' · '+('ฉบับร่าง' if j['state']!='done' else f.name),body=body)

    def say(self,line):
        with self.lock: return self.hear(line.strip(' .,!?\n'))
    def hear(self,line):
        if not self.profile() or not line or len(line)>2000: return
        line=re.sub(r'^(โอเค|เฮ้|สวัสดี)[ ,]+(?=ทุกคน|ซอร์จู|มิน|บอส|ใบชา)','',line)
        now=time.monotonic()
        names=sorted([p['name'] for p in self.people()]+['ทุกคน','ซอร์จู','ซอร์จู๋','ซอจู','Zorju','ซอร์จุ'],key=len,reverse=True)
        text=line
        called=False
        for name in names:
            if line.casefold().startswith(name.casefold()):
                text=line[len(name):].lstrip(' ,:')
                self.focus=name if name in ['ทุกคน']+[p['name'] for p in self.people()] else ''
                called=True
                break
        if not called and now>self.until and not (not self.people() and 'พนักงาน' in text): return
        text=re.sub(r'^(?:ครับ|ค่ะ|คะ|จ๋า|จ้า|นะครับ|นะคะ)(?:[ ,]+|$)','',text).strip()
        self.until=now+55
        self.current=time.time_ns()
        self.state()
        text=re.sub(r'^ช่วย\s*(?=จดว่า|จดโน้ต|ขอดู|เปิดงาน|ทวนความจำ|เปลี่ยน|แก้ไข|ทำต่อ)','',text)
        key=compact(text)
        private=bool(re.search('เก็บไว้ระหว่างเรา|ความลับ|ส่วนตัว|อย่าบอก|ห้ามบอก',key))
        scope='personal' if private else 'team'
        if re.search(r'(รหัสผ่าน|รหัสบัตร|เลขบัตร|api[- ]?key|password|access.token|รหัสโอทีพี)',text,re.I):
            return self.reply('ไม่เก็บรหัสลับในประวัติ กรุณาใช้หน้าตั้งค่าของบริการนั้น',remember=False)
        self.line('owner',line,scope)
        if not text: return self.reply('ฟังอยู่'+('ค่ะ' if self.focus=='มิน' else 'ครับ'))
        if key in ['ปิดไมค์','หยุดฟัง','ปิดไมโครโฟน']:
            self.listen=''
            self.set('profile',dict(self.profile(),mic=False))
            self.until=0;self.state()
            return self.reply('ปิดไมค์แล้ว เปิดอีกครั้งได้ในการตั้งค่า')
        if key in ['พอแล้ว','จบการสนทนา','คุยกันต่อเลย','ขอบคุณ','เลิกคุย']:
            self.focus='';self.until=0;self.state()
            return self.reply('เรียกได้เสมอนะ',False)
        if 'ตั้งค่า' in key and len(key)<15: return self.emit('settings')
        if key.startswith(('เปิดประวัติ','ขออ่านประวัติ','ขอดูประวัติ','ดูประวัติ')): return self.archive()
        if key.startswith('ลบประวัติถาวร'):
            return self.purge(key[len('ลบประวัติถาวร'):].removeprefix('เรื่อง'))
        if key=='ยืนยันลบประวัติ':
            if not self.confirm or now>self.confirm[0]: return self.reply('ไม่มีรายการรอยืนยัน')
            turns=self.confirm[1];self.confirm=None
            with self.db:
                self.db.execute('BEGIN IMMEDIATE')
                self.db.executemany('DELETE FROM lines WHERE turn=?',[(i,) for i in turns])
            self.privacy+=1
            self.sql("DELETE FROM prefs WHERE k LIKE 'team/%' AND EXISTS (SELECT 1 FROM jobs WHERE state NOT IN ('done','cancel') AND k='team/'||id||'/'||rev)")
            self.db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
            return self.reply('ลบช่วงที่เลือกออกจากประวัติแล้ว',remember=False)
        if key.startswith(('ลืม','ช่วยลืม')):
            return self.forget(re.sub(r'^(ช่วย)?ลืม(เรื่อง)?|ไปนะ$|ไป$|นะ$','',key))
        if key.startswith(('จำไว้','จำว่า','จำให้หน่อย','ช่วยจำ','เก็บไว้ระหว่างเรา','เรื่องส่วนตัว')) or private:
            if private and self.focus in ('','ทุกคน'): scope='owner'
            self.sql("UPDATE lines SET summary=?,scope=? WHERE turn=?",summary(text),scope,self.current)
            return self.reply('เก็บไว้เฉพาะเรานะ' if scope!='team' else 'จำไว้แล้ว',scope=scope)
        if key.startswith(('จำอะไร','จำได้ไหม','ทวนความจำ','จำเรื่อง','เคยคุย','จำได้มั้ย')):
            terms=re.sub('^(จำอะไร|จำได้ไหม|ทวนความจำ|จำเรื่อง|เคยคุย)(เรื่อง)?|ไว้บ้าง|บ้าง|ได้ไหม','',key)
            found=self.recall(terms)
            return self.reply(' · '.join(r['summary'] for r in found[:3]) or 'ยังไม่พบเรื่องนี้ในความจำ',remember=False)
        if key in ['ปิด','ปิดภาพ','ปิดตัวอย่าง','ปิดประวัติ','กลับห้อง']:return self.emit('dismiss')
        if re.search('ใกล้|ซูมเข้า|ซูมออก|ทั้งห้อง|มุมกว้าง',key):
            return self.emit('camera',near=not re.search('ซูมออก|ทั้งห้อง|มุมกว้าง',key),name=self.focus)
        hire=re.search(r'(?:รับ|เพิ่ม|จ้าง|สร้าง|เรียก)\s*(?:พนักงาน|คน)\s*(?:ใหม่|อีกคน|คนแรก)?\s*(?:ชื่อว่า|ชื่อ|ที่ชื่อ)?\s*([^ ,]+)(.*)',text)
        if hire:
            parts=re.split('(ถนัด|ชอบ|เก่ง|เป็นคน)',hire[1],maxsplit=1)
            return self.hire(parts[0],''.join(parts[1:])+hire[2])
        if not self.people(): return self.reply('ลองพูดว่า รับพนักงานชื่อมิน')
        if teams.command(self,key):return
        if key in ('ส่งฟอร์มที่เพิ่งดู','ส่งแบบฟอร์มที่เพิ่งดู','ยืนยันส่งฟอร์มที่เพิ่งดู','กดส่งฟอร์มที่เพิ่งดู'):
            return forms.submit(self)
        if not re.search('โพสต์|เผยแพร่|โอนเงิน|จ่ายเงิน|ชำระเงิน|ส่งเมล|ส่งอีเมล|ซื้อเครดิต|ลบประวัติ|อย่าส่ง|ห้ามส่ง|ไม่ต้องส่ง|ยังไม่ส่ง',key):
            parts=teams.split(text) or teams.independent(text,self.profile())
            if parts:
                self.sql('UPDATE lines SET summary=? WHERE turn=?',summary(text),self.current)
                return teams.assign(self,text,parts)
        if key in ['หยุดงานประจำ','พักงานประจำ','ปิดงานประจำ']:
            rules=self.get('rules',[])
            for rule in rules:
                if self.focus in (rule['staff'],'ทุกคน',''):rule['enabled']=False
            self.set('rules',rules)
            return self.reply('พักงานประจำที่มอบหมายไว้แล้ว')
        repeat=re.match(r'^(?:ทุกวัน|ทุกเช้า)\s*(?:เวลา)?\s*(\d{1,2})(?:[:.](\d{2})|\s*โมง)?\s*(?:นาฬิกา|น\.)?\s*(.+)$',text)
        if repeat:
            hour,minute=int(repeat[1]),int(repeat[2] or 0)
            if hour>23 or minute>59 or not repeat[3].strip():return self.reply('ขอเวลาและงานอีกครั้ง')
            if re.search('โพสต์|เผยแพร่|ส่งเมล|ซื้อ|จ่าย',repeat[3]):
                return self.reply('ยังตั้งเวลาเผยแพร่หรือใช้เงินไม่ได้')
            rules=self.get('rules',[])
            rule=dict(staff=self.focus,body=repeat[3],hour=hour,minute=minute,enabled=True)
            if rule not in rules:rules.append(rule)
            self.set('rules',rules)
            return self.reply('รับงานทุกวัน เวลา %02d นาฬิกา %02d นาที ระหว่างเปิดออฟฟิศ'%(hour,minute))
        actor=next((p for p in self.people() if p['name']==self.focus),None)
        build=re.match(r'^(?:ช่วย)?(?:ออกแบบ|สร้าง|ประดิษฐ์)\s*(?:เฟอร์นิเจอร์|ของตกแต่ง|ของแต่งโต๊ะ|ของประดับ)\s*(.*)',text)
        if build and actor:
            try:self.maker.generate(dict(actor=actor['id'],brief=build[1],voice=True))
            except work.Blocked as e:return self.reply(str(e))
            except ValueError:return self.reply('ลองบอกลักษณะสั้น ๆ อีกครั้ง')
            return self.reply('กำลังออกแบบให้ ลองดูตัวอย่างในโรงประดิษฐ์ได้เลย')
        if re.search('โต๊ะ',key) and re.search('จัด|เปลี่ยน|วาง|เพิ่ม|เก็บ',key) and actor:
            style=next((x for x in ('โคมไฟ','หนังสือ','ต้นไม้','เรียบ') if x in key),'เรียบ' if 'เก็บ' in key else 'auto')
            maker.style(self,actor,style,'' if style=='เรียบ' else None)
            self.state()
            return self.reply('จัดโต๊ะใหม่แล้ว')
        if key.startswith(('ขอฟัง','เปิดเสียงทีม','ฟังทีม','ฟังการประชุม')):
            self.listen=next((p['name'] for p in self.people() if p['name'] in key),'ทุกคน' if re.search('ทีม|ทุกคน|ประชุม',key) else self.focus)
            return self.reply('จะอ่านความคืบหน้าของ'+(self.listen or 'ทีม')+'ให้ฟัง')
        if key.startswith(('หยุดอ่าน','ปิดเสียงทีม','หยุดฟังทีม','พอฟังแล้ว')):
            self.listen=''
            return self.reply('จะฝากความคืบหน้าไว้ในห้อง')
        if re.search('เสื้อ|ชุด',key) and re.search('เปลี่ยน|ใส่',key):
            for i,c in enumerate(['เขียว','น้ำเงิน','ส้ม','ม่วง','เหลือง','แดง','ฟ้า','ชมพู']):
                if c in key:
                    self.sql('UPDATE people SET look=? WHERE name=?',str(i),self.focus)
                    for actor in self.people():
                        if actor['name']==self.focus:life.mood(self,actor['id'],'manual')
                    self.state()
                    return self.reply('เปลี่ยนชุดแล้ว')
        j=self.job()
        requested=re.search(r'งาน(?:ที่)?(\d+)',key)
        if requested:j=next((r for r in self.jobs() if r['id']==int(requested[1])),None)
        if re.search('ยาวเท่าไร|ยาวเท่าไหร่|กี่วินาที|หนังกี่นาที',key) and not re.search('สร้าง|ทำหนัง',key):
            films=[x for x in brain.files(self,j) if x['file'].endswith('.mp4')]
            movie=films[-1] if films else j
            if not movie or not movie['file'].endswith('.mp4'):return self.reply('ยังไม่มีหนังให้ตรวจ')
            f=(self.output/movie['file']).resolve()
            if not f.is_relative_to(self.output) or not f.is_file():return self.reply('ไม่พบไฟล์หนังแล้ว')
            try:length=float(work.run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',str(f)]))
            except (ValueError,work.Blocked):return self.reply('ตรวจความยาวไฟล์ไม่ได้')
            return self.reply(f'ตรวจจากไฟล์แล้ว ยาว {length:g} วินาที')
        if activity_view.command(self,key,j):return
        if key.startswith(('ใครทำอะไรอยู่','ดูทีม','ขอดูทีม','ทีมไหนทำอะไร','ทีมทำงานอะไร','ดูเวลาทำงาน','ดูงานพร้อมกัน','ตอนนี้ใครทำ','ตอนนี้ทีม','แบ่งทีมยังไง')):
            return self.roster.explain(j)
        if key.startswith(('ขอดูแผน','ดูแผน','เปิดแผน','ใครทำอะไร','ใครช่วย','ทีมทำอะไร','แผนงาน','แบ่งงานยังไง','แผนเป็นยังไง')):
            return brain.tell(self,j)
        switch=re.fullmatch(r'(หยุดใช้|ปิด|เปิดใช้|เปิดให้ใช้|อนุญาตให้ใช้)โปรแกรม(?:ฟรี)?([a-zA-Z0-9][a-zA-Z0-9_.+-]{0,62})',text.replace(' ',''))
        if switch:
            try:
                yes=switch[1] not in ('หยุดใช้','ปิด')
                msg=self.windows.enable(switch[2],yes) or self.cabinet.enable(switch[2].lower(),yes)
            except work.Blocked as e:msg=str(e)
            self.state()
            return self.reply(msg,remember=False)
        if key in ('รีเฟรชคลังโปรแกรม','ล้างดัชนีโปรแกรม'):
            self.set('free-index',{})
            return self.reply('จะตรวจคลังล่าสุดตอนค้นหาโปรแกรมครั้งถัดไป',remember=False)
        if key.rstrip('?') in ('เขียนภาษาอะไรได้บ้าง','เขียนภาษาไหนได้บ้าง','ใช้ภาษาอะไรได้บ้าง','ใช้ภาษาไหนได้บ้าง',
            'ดูภาษา','ดูภาษาที่ใช้ได้','ดูภาษาที่มี','ภาษาอะไรพร้อมใช้บ้าง','เขียนโปรแกรมภาษาอะไรได้บ้าง','มีภาษาอะไรบ้าง'):
            import runtimes,languages
            extra=runtimes.available(self)
            msg='ภาษาที่มากับออฟฟิศ\n'+', '.join(languages.NAMES.values())
            if extra:msg+='\n\nตัวรันเพิ่มเติมที่ทีมรู้จัก\n'+', '.join(runtimes.title(k) for k in extra)
            if self.windows.allowed():
                msg+='\n\nทีมคอมไพล์ C# และ VB.NET ได้ และติดตั้งชุดพัฒนา Windows สำหรับ C++, Rust, Java และภาษาเพิ่มเติม ลองพูดว่า “เตรียมภาษา C# พร้อมไลบรารี Newtonsoft.Json” หรือ “ตรวจภาษา Ruby ไม่ต้องติดตั้ง”'
            else:msg+='\n\nการใช้ตัวรันเพิ่มเติมปิดอยู่ในการตั้งค่าทีม'
            self.emit('preview',kind='text',title='ภาษาสำหรับสร้างเครื่องมือ',body=msg)
            return self.reply('ดูภาษาที่ทีมมีได้บนกระดาน'+(' ถ้าขาดทีมจะลองหาเพิ่มให้' if self.windows.allowed() else ''),remember=False)
        if key in ('ดูโปรแกรมฟรี','ดูโปรแกรมที่ลงได้','ติดตั้งอะไรได้บ้าง','ดูโปรแกรม','โปรแกรมที่ติดตั้ง','โปรแกรมที่ลงแล้ว','ตรวจโปรแกรมที่มี'):
            names={p['app']:p for p in self.rack.status()}
            lines=['โปรแกรมที่ทีมเลือกเอง']
            for item in self.cabinet.status():
                mode='พร้อมใช้' if item['enabled'] and self.profile().get('auto_tools',True) else 'หยุดใช้'
                lines.append(f"{item['name']} {item['version']} · {item['license']} · {mode} · ใช้ {item['uses']} ครั้ง")
            if len(lines)==1:lines.append('ยังไม่มีโปรแกรมที่ทีมดาวน์โหลด')
            lines+=['','โปรแกรม Windows และตัวรันภาษาเพิ่มเติม']
            for item in self.windows.status():
                mode='เปิดใช้' if item['enabled'] and self.windows.allowed() else 'หยุดใช้'
                scope='เฉพาะออฟฟิศ' if item['private'] else 'Windows'
                lines.append(f"{item['name']} {item['version']} · {item['license']} · {scope} · {mode} · {item['publisher']}")
            lines+=['ลองพูดว่า “หาโปรแกรมฟรีตัดต่อเสียงจากเว็บผู้พัฒนาให้ดูก่อน”','']
            lines+=['ลองบอกว่า “หาโปรแกรมฟรีจัดการไฟล์ YAML” หรือ “แปลงไฟล์ สินค้า.yaml เป็น JSON”','','โปรแกรมพื้นฐาน']
            for k,app in packages.APPS.items():
                item=names.get(k,{})
                status=item.get('version') if item.get('result')=='verified' else 'ยังไม่ได้ตรวจผ่าน'
                lines.append(app.label+' · '+status)
            self.emit('preview',kind='text',title='โปรแกรมฟรีที่ทีมจัดเตรียมได้',body='\n'.join(lines))
            return self.reply('ตรวจสถานะโปรแกรมได้บนกระดาน',remember=False)
        if key in ('ขอดูเครื่องมือ','เครื่องมือที่มี','ดูเครื่องมือ','คลังเครื่องมือ','รายการเครื่องมือ','มีเครื่องมืออะไรบ้าง','ทีมสร้างอะไรไว้บ้าง'):
            return self.shelf.show()
        if key.startswith(('ดูโค้ดเครื่องมือ','ขอดูโค้ดเครื่องมือ','ดูตัวอย่างเครื่องมือ','ดูผลทดสอบเครื่องมือ','ขอดูผลทดสอบเครื่องมือ')):
            try:return self.shelf.explain(self.shelf.match(text),'โค้ด' in key)
            except work.Blocked as exc:return self.reply(str(exc),remember=False)
        if key.startswith(('งานที่ใช้เครื่องมือ','ดูงานที่ใช้เครื่องมือ','ตรวจงานที่ใช้เครื่องมือ','ใครใช้เครื่องมือ')):
            return self.shelf.used_in(self.shelf.match(text) or 'เครื่องมือนี้')
        if key.startswith(('แก้งานที่ใช้เครื่องมือ','คำนวณใหม่ด้วยเครื่องมือ','ทวนผลเครื่องมือ')):
            return self.assign(text,'recheck')
        if key.startswith(('ย้อนรุ่นเครื่องมือ','ย้อนเวอร์ชันเครื่องมือ','หยุดใช้เครื่องมือ','ปิดเครื่องมือ')):
            try:msg=self.shelf.switch(self.shelf.match(text),key.startswith('ย้อน'))
            except work.Blocked as exc:msg=str(exc)
            self.state()
            return self.reply(msg)
        if key.startswith(('ทักษะทีม','เรียนรู้อะไร','ขอดูทักษะ')):
            return self.emit('preview',kind='text',title='วิธีทำงานที่ทีมใช้ร่วมกัน',body='\n\n'.join(brain.TOOLS[t]+' · ผ่าน '+str(m['count'])+' ครั้ง\n'+m['pattern'] for t,m in self.get('team_methods',{}).items()) or 'ยังไม่มีงานที่ตรวจผ่าน')
        if key.startswith(('ดูฟอร์ม','ขอดูฟอร์ม')):return forms.show(self,j)
        if key.startswith(('ดูภาพเว็บ','ขอดูภาพหน้าเว็บ','ดูหน้าเว็บที่เปิด','ดูหลักฐานเว็บ','เปิดภาพหน้าเว็บ')):
            parts=brain.files(self,j)
            for item in parts:
                shot=(self.output/item['file']).with_name('page.png').resolve()
                if shot.is_relative_to(self.output) and shot.is_file():
                    return self.preview(dict(item,file=str(shot.relative_to(self.output))))
            return self.reply('งานนี้ไม่มีภาพหน้าเว็บ ลองพูดว่า จับภาพหน้าเว็บ แล้วตามด้วยชื่อเว็บ')
        if key.startswith(('ขอดูชิ้น','เปิดชิ้น','ดูชิ้น','ขอดูผลงานชิ้น','ขอดูไฟล์ที่')):
            idx=re.search(r'(?:ชิ้น|ไฟล์)(?:ที่)?(\d+)',key)
            results=brain.files(self,j)
            if idx and 1<=int(idx[1])<=len(results):return self.preview(results[int(idx[1])-1])
            return self.reply('มีผลงานที่ตรวจแล้ว '+str(len(results))+' ชิ้น')
        if key.startswith(('มีคำถาม','จะถามอะไร','รออะไร','เมื่อกี้','ตอบว่า','คำตอบคือ','ตอบงาน','แป๊บนึง','แป๊บหนึ่ง')):
            pending=[r for r in self.jobs() if r['state']=='waiting' and
                     (not requested or r['id']==int(requested[1])) and (requested or self.focus in ('','ทุกคน',r['staff']))]
            if not pending:return self.reply('ยังไม่มีคำถามที่รอตอบ')
            if len(pending)>1:return self.reply('มีหลายงานรออยู่ ลองพูดว่า ตอบงานที่ '+str(pending[0]['id'])+' ว่า แล้วตามด้วยคำตอบ')
            waiting=pending[0]
            q=brain.read(self,waiting).get('question','')
            if key.startswith(('แป๊บนึง','แป๊บหนึ่ง')):return self.reply('ฝากคำถามไว้ก่อนนะ')
            answer=re.sub(r'^(?:ตอบว่า|คำตอบคือ|ตอบงาน\s*(?:ที่)?\s*\d+\s*ว่า)\s*','',text)
            if answer==text or not answer.strip():return self.reply(q,who=waiting['staff'],remember=False)
            self.sql("UPDATE jobs SET brief=brief||?,rev=rev+1,answered=1,state='queue',file='',detail='รับคำตอบแล้ว' WHERE id=? AND state='waiting'",
                     '\nคำตอบเรื่อง '+q+' · '+answer,waiting['id'])
            self.last_seen=waiting['id']
            self.state();self.wake.set()
            return self.reply('รับคำตอบแล้ว จะปรับแผนงานที่ '+str(waiting['id']))
        if key in ('เปิดโฟลเดอร์ผลงาน','เปิดแฟ้มผลงาน'):return os.startfile(str(self.output))
        if key.startswith(('เปิดปก','ขอดูปก','ดูปก')):
            cover=brain.read(self,j).get('cover')
            if cover:return self.preview(dict(j,file=cover))
            return self.reply('ยังไม่มีภาพปกแยก')
        if key.startswith(('เปิดเล่น','เล่นหนัง','เล่นคลิป','เล่นวิดีโอ','เปิดดูหนัง')):
            films=[x for x in brain.files(self,j) if x['file'].endswith('.mp4')]
            if films:j=films[-1]
            if j and j.get('file','').endswith('.mp4'):return self.preview(j,play=True)
            return self.reply('ยังไม่มีหนังให้เปิด')
        if key.startswith(('ขอดู','เปิดงาน','ดูผลงาน','ดูงาน','เปิดหนัง','เอางานมาให้ดู','เปิดตัวอย่าง')):
            requested=re.search(r'งาน(?:ที่)?(\d+)',key)
            if requested:j=next((r for r in self.jobs() if r['id']==int(requested[1])),None)
            return self.preview(j)
        if key in ('สรุปงาน','รายการงาน','มีงานอะไรบ้าง','คิวงาน'):
            return self.emit('preview',kind='text',title='สมุดงาน',body='\n\n'.join(f"งานที่ {k['id']} · {k['staff']} · {k['detail']}\n{k['brief'][:92]}" for k in self.jobs()[:18]) or 'ยังไม่มีงาน')
        if re.search('ถึงไหน|สถานะงาน|ทำอะไรอยู่|เสร็จหรือยัง|เสร็จรึยัง',key):
            return self.reply(j['detail'] if j else 'ยังไม่มีงาน')
        if re.search('^(พักงาน|หยุดงาน|ยกเลิกงาน|ทำต่อ|ทำงานต่อ|ลองใหม่|ทำอีกรอบ)',key):
            if not j: return self.reply('ยังไม่มีงาน')
            state='cancel' if 'ยกเลิก' in key else 'paused' if key.startswith(('พัก','หยุด')) else 'queue'
            if j['state']=='waiting' and state!='cancel':return self.reply(brain.read(self,j).get('question','รอคำตอบ'))
            if j['state'] in ('cancel','done'): return self.reply('งานนี้ปิดแล้ว')
            if state=='queue' and j['state'] in ('queue','run'):return self.reply('กำลังทำอยู่')
            detail=dict(paused='พักงานแล้ว',queue='กลับมาทำต่อ',cancel='ยกเลิกแล้ว')[state]
            if state in ('cancel','paused'):self.roster.invalidate(j['id'])
            self.sql('UPDATE jobs SET state=?,detail=? WHERE id=?',state,detail,j['id'])
            self.state();self.wake.set()
            return self.reply(detail)
        if re.search('โพสต์|เผยแพร่|โอนเงิน|จ่ายเงิน|ชำระเงิน|ส่งเมล|ส่งอีเมล|ซื้อเครดิต|ลบประวัติ',key) and not re.search('เขียน|ร่าง|วางแผน|แคปชัน',key):
            return self.reply('งานนี้ยังอยู่นอกสิทธิ์ที่เปิดไว้ จึงยังไม่ได้ทำรายการ')
        self.sql('UPDATE lines SET summary=? WHERE turn=?',summary(text),self.current)
        if j and key.startswith(('แก้','เปลี่ยน','เอาโทน','เพิ่มฉาก','ขอให้','ปรับ','ขอเปลี่ยน','ขอแก้')):
            if j['kind']=='bundle':
                return self.reply('พูดว่า ดูงานทีม ตามด้วยหมายเลข แล้วบอกว่าจะปรับงานส่วนนั้นอย่างไร')
            self.roster.invalidate(j['id'])
            self.sql("UPDATE jobs SET brief=brief||?,rev=rev+1,answered=0,state='queue',file='',detail='รับคำแก้แล้ว' WHERE id=?",
                     '\nแก้ไขล่าสุด '+text,j['id'])
            self.emit('clearBoard');self.state();self.wake.set()
            return self.reply('รับคำแก้แล้ว เก็บฉบับเดิมไว้ให้')
        if re.search(r'^(สวัสดี|ทำไม|ถาม|ขอถาม|คุย|รู้จัก|สบายดี|ช่วยตอบ|วันนี้เป็น|ตอนนี้กี่|อธิบาย|บอกหน่อย|อะไรคือ)',key):
            self.assign(text,'chat')
        else:self.assign(text)

    def daily(self,now):
        if not self.people():return
        today=now.strftime('%Y-%m-%d')
        for r in self.get('rules',[]):
            if not r['enabled']:continue
            late=(now.hour-r['hour'])*60+now.minute-r['minute']
            if late<0:continue
            fingerprint=hashlib.sha256(encode(r).encode()).hexdigest()
            if self.sql('SELECT * FROM assignments WHERE day=? AND body=?',today,fingerprint):continue
            previous=(self.current,self.focus,self.until,self.last_seen)
            self.current=time.time_ns();self.focus=r['staff']
            try:
                with self.db:
                    self.db.execute('BEGIN IMMEDIATE')
                    if late>=60 and re.search('ช่วงเช้า|เปิดร้าน|เฉพาะเวลา|โปรโมชัน',r['body']):
                        self.reply('ข้ามงานประจำที่พ้นช่วงเวลาแล้ว',False,remember=False)
                    else:self.assign(r['body'],scheduled=True)
                    self.sql('INSERT INTO assignments VALUES(?,?,?)',today,fingerprint,now.isoformat())
            finally:self.current,self.focus,self.until,self.last_seen=previous

    def notes(self):
        while not self.stop.wait(.2):
            with self.lock:
                notes=self.sql("SELECT * FROM jobs WHERE kind='note' AND state='queue' ORDER BY priority,id LIMIT 1")
                if not notes:continue
                j=notes[0]
                if j['id'] in self.roster.running:continue
                j['_lease']=self.roster.generation(j['id'])
                self.sql("UPDATE jobs SET state='run' WHERE id=?",j['id'])
            try:self.execute(j)
            except Exception:
                traceback.print_exc()
                self.sql("UPDATE jobs SET state='blocked',detail='จดไม่สำเร็จ' WHERE id=? AND rev=? AND state='run'",j['id'],j['rev'])
            self.state()

    def loop(self):
        check=0
        while not self.stop.is_set():
            with self.lock:
                if time.monotonic()>check:
                    check=time.monotonic()+15
                    try:self.daily(datetime.now())
                    except Exception:traceback.print_exc()
                for jid,due in list(self.defer.items()):
                    if time.monotonic()>=due:
                        self.defer.pop(jid,None)
                        self.sql("UPDATE jobs SET state='queue' WHERE id=? AND state='deferred'",jid)
                handoff.refresh(self)
                self.roster.dispatch()
            self.wake.wait(.35)
            self.wake.clear()

    def execute(self,j):
        folder=self.output/("job-%04d-v%d"%(j['id'],j['rev']))
        folder.mkdir(exist_ok=True)
        key=(j['id'],j['rev'])
        privacy=self.privacy
        lease=j.get('_lease',self.roster.generation(j['id']))
        def alive():
            return bool(not self.stop.is_set() and self.roster.generation(j['id'])==lease and self.sql("SELECT id FROM jobs WHERE id=? AND rev=? AND state='run'",*key))
        def yield_between_shots():
            with self.lock:
                if not alive():return True
                others=self.sql("SELECT * FROM jobs WHERE state='queue'")
                now=time.time()
                if others and min(brain.pace(x,now) for x in others)<brain.pace(j,now) and (not self.worker.is_alive() or len(self.roster.running)>=crew.capacity(self)):
                    self.sql("UPDATE jobs SET state='queue',detail='เก็บขั้นล่าสุดไว้แล้ว แทรกงานสำคัญก่อน' WHERE id=? AND rev=?",*key)
                    return True
                return False
        j['yield_between_shots']=yield_between_shots
        reviewers=[p for p in self.people() if p['name']!=j['staff']]
        reviewer=next((p for p in reviewers if re.search('ตรวจ|ตัดต่อ|ทวน',p['skill'])),reviewers[0] if reviewers else None)
        def update(detail,path=None,final='run',actor=None):
            with self.lock:
                if not alive(): raise work.Interrupted()
                if path and privacy!=self.privacy:
                    raise work.Blocked('ความจำเปลี่ยนระหว่างทำงาน ขอทวนคำสั่งใหม่')
                if path:
                    self.sql('UPDATE jobs SET detail=?,state=?,file=? WHERE id=? AND rev=?',
                             detail,final,str(path.relative_to(self.output)),*key)
                else: self.sql('UPDATE jobs SET detail=?,state=? WHERE id=? AND rev=?',detail,final,*key)
                if actor and actor!=j['staff']:
                    self.helpers[j['id']]=actor
                elif not actor and reviewer and final=='run' and ('กำลังตรวจ' in detail or 'ตัดต่อและตรวจ' in detail):
                    actor=reviewer['name']
                    self.helpers[j['id']]=actor
                else:self.helpers.pop(j['id'],None)
                self.state()
                actor=actor or j['staff']
                self.reply(detail,self.listen in (actor,'ทุกคน') and final not in ('blocked','waiting'),who=actor,remember=False)
            if path:
                self.preview(dict(j,file=str(path.relative_to(self.output))),True)
        try:
            model=next((p['model'] for p in self.people() if p['name']==j['staff'] and p.get('model')),None) or self.profile().get('model','')
            update('เริ่มงานแล้ว')
            if j['kind']=='chat':
                recent=self.sql("SELECT who,body FROM lines WHERE scope='team' AND pair=? ORDER BY id DESC LIMIT 10",j['staff'])
                context='\n'.join(r['who']+' '+r['body'] for r in reversed(recent))[:1400]
                answer=work.ask(model,'คุณคือ '+j['staff']+' พนักงานใน Zorju ตอบเจ้าของเป็นภาษาพูดไทยสั้น ๆ ไม่เกิน 2 ประโยค อย่าอ้างว่าทำงานภายนอกหรือรู้สิ่งที่ไม่มีข้อมูล',context+'\nคำถามล่าสุด '+j['brief'],480)
                with self.lock:
                    if privacy!=self.privacy:raise work.Blocked('ความจำเปลี่ยน กรุณาถามอีกครั้ง')
                    update('ตอบคำถามแล้ว',final='done')
                    self.reply(answer,True,who=j['staff'],remember=False)
                    self.sql("INSERT INTO lines(stamp,who,pair,body,summary,scope,turn) VALUES(?,?,?,?,?,?,?)",
                        datetime.now().isoformat(timespec='seconds'),j['staff'],j['staff'],answer,'','team',j.get('origin',0))
                return
            if j['kind']=='bundle':
                result,detail=handoff.deliver(self,j,folder,alive,update)
            elif j['kind']=='note':
                result,detail=work.document(j,folder,model,'',update,alive)
            else:
                result,detail=brain.Team(self,j,folder,model,update,alive).run()
            update(detail,result,'done')
        except work.Interrupted:pass
        except brain.Question as exc:
            if alive():
                update(str(exc),final='waiting')
                self.reply(str(exc),True,who=j['staff'],remember=False)
        except Exception as e:
            if not isinstance(e,work.Blocked):traceback.print_exc()
            if alive():
                if isinstance(e,work.Blocked) and 'การ์ดจอ' in str(e):
                    with self.lock:
                        self.defer[j['id']]=time.monotonic()+35
                        update('รอคิวเครื่อง จะกลับมาตรวจอัตโนมัติ',final='deferred')
                    return
                msg=str(e) if isinstance(e,work.Blocked) else 'เครื่องมือในเครื่องทำงานไม่สำเร็จ ลองตรวจบริการแล้วบอกให้ทำต่อ'
                update(msg,final='blocked')
                self.reply(msg,True,who=j['staff'],remember=False)
    def dispatch(self,m):
        action=m.get('op')
        if action=='hello':
            self.windows.discover()
            self.available=work.models()
            self.available.sort(key=lambda x:(x!='qwen3.5:9b',x))
            self.state()
            j=self.job()
            if j and j['file']:self.preview(j,True)
        elif action=='motionResult':self.studio.receive(m)
        elif action in ('decorTick','decorPlace','decorToggle','objectUse'):self.habitat.dispatch(m)
        elif action in ('animateObject','makeObject','cancelObject','storeObject','dropObject','setDesk'):self.maker.dispatch(m)
        elif action in ('layoutSuggest','layoutApply','layoutSave','skySave','weather','gallery','shareDesign'):self.life.dispatch(m)
        elif action=='styleSave':atelier.save(self,m)
        elif action=='inspire':self.stylist.start(m)
        elif action=='catalog':self.model_store.scan()
        elif action=='download':self.model_store.start(m.get('name'),m.get('approved') is True)
        elif action=='cancelDownload':self.model_store.stop.set()
        elif action=='recruit': self.recruit(m)
        elif action=='configure': self.configure(m)
        elif action=='enroll': self.voices.enroll(bool(m['active']))
        elif action=='talking':
            self.voices.speaking=bool(m['active'])
            self.voices.generation+=1
            self.voices.pause_until=time.monotonic()+.45
        elif action=='lock':
            self.voices.locked=bool(m['active'])
            self.listen=''
            self.voices.generation+=1
            self.until=0
            self.voices.enroll(False)
            self.emit('dismiss')
        elif action=='siteLogin':self.profiles.login(m.get('url'))
        elif action=='folder':os.startfile(str(self.output))
        elif action=='refresh':
            self.available=work.models();self.state()

def main():
    if sys.argv[1:]==['--office-js-child']:
        import lab
        return lab.child()
    sys.stdout.reconfigure(encoding='utf8')
    sys.stderr.reconfigure(encoding='utf8')
    if getattr(sys,'frozen',False) and sys.argv[1:]==['--prepare-speech']:
        import speech_assets
        speech_assets.ensure(Path(sys.executable).parent/'models')
        return
    import voice
    if sys.argv[1:]==['--audio-test']:
        import sounddevice
        import numpy as np
        import narration
        import tempfile
        samples=np.frombuffer(sys.stdin.buffer.read(16000*4*20),np.float32).copy()
        speech=voice.Speech()
        speech.names='มิน บอส'
        print(encode({'components':len(speech.vector(samples)), 'text':speech.transcribe(samples),'thai_model':bool(speech.helper)}),flush=True)
        with tempfile.TemporaryDirectory() as folder:
            print('thai_speech_sec',narration.thai('ทดสอบการอ่านภาษาไทย',Path(folder)/'check.wav'))
        return
    sys.stdin.reconfigure(encoding='utf8')
    guard=threading.Lock()
    def send(event,**payload):
        with guard: print(encode(dict(event=event,**payload)),flush=True)
    office=Office(HOME,send)
    office.voices=voice.Listener(send,office.say,office.get,office.set)
    office.voices.thread.start()
    office.quick.start()
    office.worker.start()
    for line in sys.stdin:
        try:
            data=json.loads(line)
            if data.get('op')=='quit':break
            office.dispatch(data)
        except Exception:
            traceback.print_exc()
            send('say',name='Zorju',text='ตรวจการตั้งค่าแล้วลองใหม่')
    office.stop.set()
    office.voices.stop.set()
    office.wake.set()
    office.voices.thread.join(1)
    office.worker.join(1)
    office.quick.join(1)
    office.roster.finish()

if __name__=='__main__': main()
