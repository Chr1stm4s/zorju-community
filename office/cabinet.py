"""Private Windows portable programs shared by all office staff, acquired only on demand."""
from __future__ import annotations
import json,os,re,threading,time,uuid
import capsule,choose_tool,free_catalog,projects
from free_catalog import Unavailable,sha

INDEX_LOCK=threading.RLock()
BINS=[threading.RLock() for _ in range(97)]
def gate(key):return BINS[int(sha(key.encode())[:8],16)%len(BINS)]
def dump(value):return json.dumps(value,ensure_ascii=False,separators=(',',':'),sort_keys=True)
def checked(path,bound):
    if not projects.safe(path) or not path.is_file() or path.stat().st_size>bound:
        raise Unavailable('ไฟล์เครื่องมือเปลี่ยนไป ต้องตรวจรุ่นใหม่')
    with path.open('rb') as fh:
        data=fh.read(bound+1)
    if len(data)>bound:raise Unavailable('ไฟล์ใหญ่กว่าขนาดที่ตรวจได้')
    return data
def publish(path,data):
    if path.is_symlink() or (path.exists() and (not path.is_file() or not projects.safe(path))):
        raise Unavailable('ตำแหน่งจัดเก็บเครื่องมือไม่ปลอดภัย')
    stage=path.with_name(uuid.uuid4().hex+'.partial')
    try:
        with stage.open('xb') as h:h.write(data)
        os.replace(stage,path)
    finally:stage.unlink(missing_ok=True)

class Cabinet:
    def __init__(self,o):
        self.o=o
        self.root=o.root/'Extensions'/'Free'
        o.sql("""CREATE TABLE IF NOT EXISTS free_tools(
             app TEXT PRIMARY KEY, manifest TEXT NOT NULL, proof TEXT NOT NULL, binary_hash TEXT NOT NULL,
             enabled INTEGER NOT NULL, employee TEXT, job INTEGER, stamp INTEGER, uses INTEGER DEFAULT 0)""")
        self.cached=None
    def folder(self):
        for p in [self.root.parent,self.root]:
            if p.is_symlink() or (p.exists() and (not projects.safe(p) or not p.is_dir())):
                raise Unavailable('ตำแหน่งคลังโปรแกรมเปลี่ยนไป จึงหยุดใช้งานก่อน')
            p.mkdir(exist_ok=True)
        if not self.root.resolve().is_relative_to(self.o.root):raise Unavailable('แฟ้มโปรแกรมอยู่นอกออฟฟิศ')
        return self.root
    def require(self):
        if self.o.profile().get('auto_tools',True) is not True:
            raise Unavailable('ปิดการหาและใช้โปรแกรมฟรีอัตโนมัติอยู่ เปิดได้ในตั้งค่าทีม')
    def check(self,guard):
        guard()
        self.require()
    def index(self,guard,report,refresh=False):
        with INDEX_LOCK:
            self.check(guard)
            path=self.folder()/'index.zip'
            meta=self.o.get('free-index',{})
            digest=meta.get('digest','')
            if not refresh and 0<=time.time()-meta.get('stamp',0)<86400 and digest:
                if self.cached and self.cached[0]==digest:return self.cached[1]
                if path.exists():
                    raw=checked(path,free_catalog.INDEX_LIMIT)
                    if sha(raw)!=digest:raise Unavailable('ดัชนีโปรแกรมเปลี่ยนไป บอกให้รีเฟรชคลังโปรแกรม')
                    items=free_catalog.unpack_index(raw)
                    self.cached=(digest,items)
                    return items
            report('กำลังตรวจรายการเครื่องมือฟรีจากคลังกลาง')
            raw=free_catalog.Releases(lambda:self.check(guard)).download(free_catalog.MAIN)
            items=free_catalog.unpack_index(raw)
            digest=sha(raw)
            with self.o.lock:
                self.check(guard)
                publish(path,raw)
                self.o.set('free-index',dict(digest=digest,stamp=time.time(),count=len(items),
                        commit=next(iter(items.values()))['commit']))
                self.cached=(digest,items)
            return items
    def status(self):
        rows=self.o.sql('SELECT * FROM free_tools ORDER BY stamp DESC')
        return [dict(name=r['app'],version=m['version'],license=m['license'],description=m['description'],
                source=m['source'],enabled=bool(r['enabled']),employee=r['employee'],uses=r['uses'])
                for r in rows for m in [json.loads(r['manifest'])]]
    def enable(self,name,yes):
        if not re.fullmatch(free_catalog.CODE,name):raise Unavailable('ขอชื่อโปรแกรมที่ติดตั้งในออฟฟิศ')
        with self.o.lock:
            if not self.o.sql('SELECT app FROM free_tools WHERE app=?',name):
                raise Unavailable('ยังไม่มีโปรแกรมนี้อยู่ในคลังของทีม')
            self.o.sql('UPDATE free_tools SET enabled=? WHERE app=?',int(yes),name)
        return ('เปิดให้ทีมใช้ ' if yes else 'หยุดใช้ ')+name+' แล้ว'
    def read(self,name,expected=None):
        self.require()
        rows=self.o.sql('SELECT * FROM free_tools WHERE app=?',name)
        if not rows:raise Unavailable('ยังไม่ได้ติดตั้งโปรแกรมนี้')
        row=rows[0]
        if not row['enabled']:raise Unavailable('เจ้าของให้หยุดใช้ '+name+' แล้ว')
        digest=row['binary_hash']
        if not re.fullmatch('[a-f0-9]{64}',digest) or (expected and expected!=digest):raise Unavailable('โปรแกรมเปลี่ยนรุ่นแล้ว')
        folder=self.folder()
        if not re.fullmatch('[a-f0-9]{64}',row['proof']):raise Unavailable('หลักฐานยืนยันรุ่นไม่ครบ')
        record=folder/(row['proof']+'.json')
        meta=checked(record if record.exists() else folder/(digest+'.json'),32000)
        if sha(meta)!=row['proof'] or meta.decode('utf8')!=row['manifest']:raise Unavailable('ข้อมูลยืนยันโปรแกรมเปลี่ยนหลังติดตั้ง')
        item=json.loads(meta)
        path=folder/(digest+'.bin')
        if item['name']!=name or sha(checked(path,free_catalog.LIMIT))!=digest:
            raise Unavailable('โปรแกรมเปลี่ยนหลังตรวจ จึงหยุดใช้ตัวนี้')
        return item,path,digest
    def existing(self):
        return [json.loads(r['manifest']) for r in self.o.sql('SELECT manifest FROM free_tools')]
    def select(self,brief,guard,report,ask=None,*,listing=False,check_only=False,keywords=None,exclude=()):
        self.check(guard)
        choose_tool.validate(brief)
        name=choose_tool.specified(brief) if keywords is None else ''
        words=keywords or ([] if name else choose_tool.features(brief,ask))
        if not name and not words:raise Unavailable('ยังจับหน้าที่โปรแกรมไม่ได้ ลองบอกงานหรือชนิดไฟล์ที่ต้องการ')
        def remaining(rows):
            return (item for item in rows if item['name'] not in exclude)
        if not listing and 'อัปเดต' not in brief and 'อัพเดต' not in brief:
            candidates=choose_tool.choose(list(remaining(self.existing())),name,words,brief,ask,False)
            if candidates and (name or check_only or all(k in set(choose_tool.tokens(candidates[0]['description'])) for k in words[:2])):
                self.read(candidates[0]['name'])
                return candidates
        if check_only:raise Unavailable('ยังไม่ได้ติดตั้งโปรแกรมที่ตรงกับงานนี้')
        items=self.index(guard,report)
        selected=choose_tool.choose(list(remaining(items.values())),name,words,brief,ask,listing)
        self.check(guard)
        if not selected:raise free_catalog.NoMatch('ไม่พบโปรแกรมฟรีที่ตรงงานและตรวจสอบได้ ลองบอกผลลัพธ์ที่ต้องการให้ทีมสร้างเอง')
        return selected
    def prepare(self,item,employee,job,guard,report,preflight=None):
        name=item['name']
        with gate(name):
            self.check(guard)
            rows=self.o.sql('SELECT * FROM free_tools WHERE app=?',name)
            if rows:
                stored,path,digest=self.read(name)
                if stored==item or stored['checksum']==item['checksum']:
                    report('ใช้ '+name+' รุ่นที่ตรวจแล้วจากเครื่อง')
                    if preflight:preflight(path,digest)
                    return stored,digest,False
            # Only an entry from our verified in-process index may trigger a download.
            if not self.cached or self.cached[1].get(name)!=item:
                raise Unavailable('รายการโปรแกรมเปลี่ยนไป ขอค้นรุ่นใหม่ก่อน')
            folder=self.folder()
            with self.o.lock:
                attempt=self.o.db.execute("INSERT INTO installations(job,employee,app,method,stamp,result) VALUES(?,?,?,?,?,'starting')",
                                      (job,employee,name,'portable',time.time_ns())).lastrowid
            try:
                report('เลือก '+name+' '+item['version']+' · '+item['license']+' กำลังตรวจไฟล์จากผู้พัฒนา')
                raw=free_catalog.Releases(lambda:self.check(guard)).download(item['source'])
                code=free_catalog.executable(item,raw)
                digest=sha(code)
                self.check(guard)
                report('ไฟล์ตรงกับคลัง กำลังลองเปิด '+name+' ในพื้นที่แยก')
                stage=folder/(uuid.uuid4().hex+'.trial')
                try:
                    publish(stage,code)
                    self.check(guard)
                    probe=capsule.probe(stage,digest,item['version'],lambda:self.check(guard))
                    if preflight:preflight(stage,digest)
                finally:stage.unlink(missing_ok=True)
                record=dict(item,probe=probe)
                meta=dump(record).encode()
                with self.o.lock:
                    self.check(guard)
                    publish(folder/(digest+'.bin'),code)
                    publish(folder/(sha(meta)+'.json'),meta)
                    if sha(checked(folder/(digest+'.bin'),free_catalog.LIMIT))!=digest or checked(folder/(sha(meta)+'.json'),32000)!=meta:
                        raise Unavailable('ตรวจไฟล์หลังติดตั้งไม่ผ่าน')
                    self.o.db.execute('BEGIN IMMEDIATE')
                    try:
                        self.o.sql('INSERT OR REPLACE INTO free_tools VALUES(?,?,?,?,1,?,?,?,0)',
                                   name,meta.decode(),sha(meta),digest,employee,job,time.time_ns())
                        self.o.sql("UPDATE installations SET result='verified',version=? WHERE id=?",item['version'],attempt)
                        self.o.db.commit()
                    except BaseException:
                        self.o.db.rollback()
                        raise
                return record,digest,True
            except BaseException:
                self.o.sql("UPDATE installations SET result='blocked' WHERE id=?",attempt)
                raise
    def invoke(self,name,digest,args,content,guard,*,copy_as='stream'):
        self.check(guard)
        item,path,verified=self.read(name,digest)
        value=capsule.run(path,verified,args,content,copy_as=copy_as)
        with self.o.lock:
            self.check(guard)
            row=self.o.sql('SELECT enabled,binary_hash FROM free_tools WHERE app=?',name)
            if not row or not row[0]['enabled'] or row[0]['binary_hash']!=digest:
                raise Unavailable('มีการหยุดใช้หรือเปลี่ยนรุ่นระหว่างทำงาน')
        return value
    def counted(self,job,rev,step,name,digest,guard):
        with self.o.lock:
            self.check(guard)
            key=f'free-use/{job}/{rev}/{step}'
            if self.o.get(key)!=digest:
                self.o.sql('UPDATE free_tools SET uses=uses+1 WHERE app=? AND binary_hash=? AND enabled=1',name,digest)
                self.o.set(key,digest)
