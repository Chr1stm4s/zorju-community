"""A durable join for independent teams. Waiting for inputs never takes a worker slot."""
from __future__ import annotations
import hashlib
import json
import os
import re
import time
import zipfile
from pathlib import Path
import evidence
import packages
import projects
import work

END=re.compile(r'\s*(?:พอ(?:ทำ)?เสร็จ(?:แล้ว)?|เสร็จแล้ว|จากนั้น|สุดท้าย|แล้วค่อย|แล้วให้|แล้ว)\s*(?:ช่วย|ให้)?\s*(?:รวบรวม|รวม|รวมเล่ม)(?:ผล)?(?:งาน|ไฟล์|รายงาน|เอกสาร)(?:ของ)?(?:ทุกทีม|ทั้งสองทีม|ทั้งหมด|ทั้งหมดทุกทีม|ทุกคน)?\s*(?:มา)?(?:เป็น|ไว้ใน|ไว้|ให้)?\s*(?:ชุด\s*เดี่?ยว(?:กัน)?|เล่ม\s*เดี่?ยว|ไฟล์\s*เดี่?ยว|ชุด|ไฟล์|เอกสาร|รายงาน|เล่ม)?\s*(?:word|เวิร์ด|ซิป|zip|เดียว|เดียวกัน|พร้อมไฟล์ต้นฉบับ)?\s*(?:ให้(?:ด้วย|ที|หน่อย)|ด้วย|นะ|ครับ|ค่ะ|เลย)?\s*$',re.I)
SUMMARY='สรุปงานทุกทีม.docx'
ARCHIVE='ผลงานทุกทีม.zip'

def split_last(parts):
    parts=parts[:]
    end=END.search(parts[-1])
    if not end or end.start()<3:return parts,False
    parts[-1]=parts[-1][:end.start()].strip(' ,')
    return parts,True

def reserve(o,turn,rows):
    people=list(dict.fromkeys(p for r in rows for p in r['people']))
    lead=max(people,key=lambda n:bool(re.search('เอกสาร|สรุป|รายงาน|ตรวจ',next((p['skill'] for p in o.people() if p['name']==n),''))))
    cur=o.db.execute("""INSERT INTO jobs(staff,brief,kind,state,detail,priority,created,origin,auto)
                       VALUES(?,?,'bundle','joining',?,2,?,?,1)""",
                     (lead,'รวมผลงานทุกทีมเป็นชุดเดียว','รอผลงานที่ตรวจแล้วจากทุกทีม',time.time(),o.current))
    jid=cur.lastrowid
    o.set('joined/'+str(turn),jid)
    o.set('bundle/'+str(jid),rows)
    o.last_seen=jid
    return lead

def request(o,turn,rows):
    if not rows:return o.reply('ยังไม่มีชุดงานให้รวม ลองแบ่งทีมก่อน')
    prior=o.get('joined/'+str(turn),0)
    if prior and o.sql("SELECT id FROM jobs WHERE id=? AND state IN ('joining','run','queue','deferred','paused')",prior):
        o.last_seen=prior
        return o.reply('รับงานรวมชุดนี้ไว้แล้ว พูดว่า ดูงานรวม เพื่อติดตามได้')
    with o.intake():
        lead=reserve(o,turn,rows)
    o.reply('เมื่อครบทุกทีม '+lead+' จะรวมรายงานกับไฟล์จริงให้ในชุดเดียว',who=lead,remember=False)

def latest(o):
    jid=o.get('joined/'+o.get('latest_company',''),0)
    rows=o.sql("SELECT * FROM jobs WHERE id=? AND kind='bundle'",jid)
    return rows[0] if rows else None

def command(o,key):
    if re.fullmatch(r'(?:ช่วย|ขอ)?(?:รวบรวม|รวม)(?:ผล)?งาน(?:ของ)?ทุกทีม(?:เป็น(?:รายงาน|ไฟล์|เล่ม|ชุด)?(?:เดียว|word|zip|เวิร์ด|ซิป))?(?:ให้ที|หน่อย|ด้วย)?',key):
        turn=o.get('latest_company','')
        request(o,turn,o.get('company/'+turn,[]))
        return True
    if key not in ('เปิดแฟ้มงานรวม','เปิดโฟลเดอร์งานรวม','ดูงานรวม','ดูรายงานรวม','ขอดูงานรวม','เปิดงานรวม','ดูชุดงาน','ขอดูชุดงาน'):
        return False
    j=latest(o)
    if not j:
        o.reply('ยังไม่มีชุดงาน ลองพูดว่า รวมงานทุกทีม')
        return True
    o.last_seen=j['id']
    if j['state']!='done':o.reply(j['detail'])
    else:
        meta=o.get('bundle-proof/'+str(j['id']),{})
        path=(o.output/j['file']).resolve()
        archive=path.with_name(ARCHIVE)
        if (not path.is_relative_to(o.output) or not path.is_file() or not projects.safe(archive)
             or evidence.digest(path)!=meta.get('summary') or evidence.digest(archive)!=meta.get('archive')):
            o.reply('ไฟล์ชุดนี้เปลี่ยนไป ลองสั่งรวมงานทุกทีมใหม่')
        elif 'แฟ้ม' in key or 'โฟลเดอร์' in key:os.startfile(str(path.parent))
        else:o.preview(j)
    return True

def sources(o,j):
    rows=o.get('bundle/'+str(j['id']),[])
    return [(r,next(iter(o.sql('SELECT * FROM jobs WHERE id=?',r['job'])),None)) for r in rows]

def refresh(o):
    changed=False
    for j in o.sql("SELECT * FROM jobs WHERE kind='bundle' AND state IN ('joining','queue')"):
        teams=sources(o,j)
        if not teams or any(not row or row['state']=='cancel' for _,row in teams):
            state,detail='cancel','หยุดรวมงานเพราะมีทีมยกเลิก'
        else:
            missing=[str(r['number']) for r,row in teams if row['state']!='done']
            if missing:state,detail='joining','รอทีม '+', '.join(missing)+' ส่งงานที่ตรวจแล้ว'
            else:state,detail='queue','ครบทุกทีมแล้ว กำลังเตรียมรวมงาน'
        if state!=j['state'] or detail!=j['detail']:
            o.sql("UPDATE jobs SET state=?,detail=? WHERE id=?",state,detail,j['id'])
            changed=True
    if changed:o.state()

def snapshot(o,teams):
    import brain
    rows=[]
    for group,j in teams:
        if not j or j['state']!='done' or not j['file']:raise work.Blocked('มีทีมที่ยังไม่ส่งผลงาน')
        folder=o.output/('job-%04d-v%d'%(j['id'],j['rev']))
        path=(o.output/j['file']).resolve()
        d=brain.read(o,j)
        done=d.get('done',{})
        if not done and j['kind']=='note' and path.is_relative_to(folder) and path.is_file():
            done={'1':dict(file=j['file'],hash=evidence.digest(path),tool='note',deliver=True)}
        files=[]
        for k,record in sorted(done.items(),key=lambda kv:int(kv[0])):
            p=evidence.verify(o,folder,record)
            if not p:raise work.Blocked(f"ผลงานหรือเครื่องมือของทีม {group['number']} เปลี่ยนหลังตรวจ ขอให้ทวนงานทีมนั้น")
            if not record.get('deliver') or record['tool'] in ('implement','tests'):continue
            if p.suffix.lower() not in ('.md','.txt','.png','.jpg','.jpeg','.docx','.xlsx','.json','.yaml','.csv','.html','.mp4'):
                raise work.Blocked('ยังรวมไฟล์ชนิดนี้ไม่ได้')
            files.append((p,record['hash']))
            if record['tool']=='browse' and 'page.png' in record.get('receipts',{}):
                files.append((p.with_name('page.png'),record['receipts']['page.png']))
        if path not in [p for p,_ in files]:raise work.Blocked('ยังตรวจที่มาของไฟล์หลักไม่ได้')
        files.sort(key=lambda v:v[0]!=path)
        rows.append((group['number'],j['id'],j['rev'],group['people'],files))
    return rows

def compose(rows):
    lines=['ผลงานจาก '+str(len(rows))+' ทีม','Zorju   ·   '+time.strftime('%d/%m/%Y   %H:%M'),'']
    pictures={}
    copies=[]
    for no,jid,rev,names,files in rows:
        lines+=['ทีม '+str(no)+'    '+'  ·  '.join(names),'งานที่ '+str(jid)+'   ฉบับ '+str(rev)]
        for index,(path,checksum) in enumerate(files,1):
            name=f'ทีม {no}/{index:02d}-{path.name}'
            copies.append((name,path,checksum))
            if index==1 or path.name=='page.png':
                if path.suffix in ('.md','.txt','.json','.yaml','.csv','.docx'):
                    if path.suffix=='.docx':content=packages.word_text(path)
                    else:
                        with path.open(encoding='utf-8-sig') as fh:content=fh.read(2100)
                    snippet=content.strip().replace('\t','  ')
                    if len(snippet)>1300:snippet=snippet[:1300].rstrip()+'…  อ่านต่อในไฟล์แนบ'
                    lines+=snippet.splitlines()[:32]
                elif path.suffix=='.png' and path.stat().st_size<=3_000_000:
                    pictures[len(lines)]=path.read_bytes()
            lines.append('ไฟล์แนบ   '+name)
        lines.append('')
    return '\n'.join(lines),pictures,copies

def package(files,summary,folder,check):
    archive=folder/ARCHIVE
    temp=archive.with_suffix('.partial')
    if temp.exists() and not projects.safe(temp):raise work.Blocked('แฟ้มชั่วคราวเปลี่ยนไป')
    with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        z.write(summary,SUMMARY)
        for name,p,_ in files:
            check()
            z.write(p,name,compress_type=zipfile.ZIP_STORED if p.suffix in ('.mp4','.png','.docx','.jpg') else zipfile.ZIP_DEFLATED)
    check()
    temp.replace(archive)
    return archive

def deliver(o,j,folder,alive,update):
    def guard():
        if not alive():raise work.Interrupted()
    if not projects.safe(folder) or folder.resolve().parent!=o.output:raise work.Blocked('ยืนยันแฟ้มส่งงานไม่ได้')
    lead=j['staff']
    with o.roster.perform(j,1,lead,'รวมงาน','รวบรวมผลงานที่ตรวจแล้ว',guard):
        update('กำลังรวมไฟล์จากแต่ละทีม',actor=lead)
        records=snapshot(o,sources(o,j))
        if not records:raise work.Blocked('ไม่พบงานให้รวม')
        text,images,files=compose(records)
        summary=work.atomic(folder/SUMMARY,packages.docx(text,images))
        archive=package(files,summary,folder,guard)
    reviewer=next((n for row in records for n in row[3] if n!=lead),lead)
    with o.roster.perform(j,2,reviewer,'ตรวจชุดงาน','เทียบทุกไฟล์กับผลงานจริง',guard):
        update('กำลังเปิดชุดงานและตรวจทีละไฟล์',actor=reviewer)
        if ''.join(packages.word_text(summary).split())!=''.join(text.split()):raise work.Blocked('รายงานรวมมีข้อความไม่ครบ')
        expected={name:checksum for name,_,checksum in files}
        expected[SUMMARY]=evidence.digest(summary)
        with zipfile.ZipFile(archive) as z:
            if sorted(z.namelist())!=sorted(expected):raise work.Blocked('จำนวนไฟล์ในชุดยังไม่ตรงกัน')
            for name,digest in expected.items():
                guard()
                with z.open(name) as stream:
                    if hashlib.file_digest(stream,'sha256').hexdigest()!=digest:raise work.Blocked('ไฟล์ในชุดเปลี่ยนไป')
        if snapshot(o,sources(o,j))!=records:raise work.Blocked('มีทีมที่เปลี่ยนงานระหว่างรวม ขอให้ทำต่ออีกครั้ง')
        with o.lock:
            guard()
            o.set('bundle-proof/'+str(j['id']),dict(summary=expected[SUMMARY],archive=evidence.digest(archive),
                    versions=[r[:3] for r in records],checked_by=reviewer))
    return summary,f'รวม {len(records)} ทีมแล้ว มี {len(files)} ไฟล์พร้อมรายงาน พูดว่า เปิดแฟ้มงานรวม'
