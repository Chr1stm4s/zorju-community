"""Partition a multi-team voice order before the scheduler starts. A team has its own context and results."""
import re
import projects,sites,forge,handoff
NUMBERS={'แรก':1,'หนึ่ง':1,'สอง':2,'สาม':3,'สี่':4,'ห้า':5,'หก':6,'1':1,'2':2,'3':3,'4':4,'5':5,'6':6}
NEXT=r'(?:ส่วน|แล้วให้|และให้|กับ|แล้วก็|แล้ว|และ)?\s*(?:อีก\s*(?:ทีม|กลุ่ม|งาน)(?:\s*หนึ่ง)?|(?:ทีม|กลุ่ม|งาน)\s*(?:ที่)?\s*(?:สอง|สาม|สี่|ห้า|หก|[2-6]))\s*'
START=r'^(?:(?:ทุกคน|ช่วย|ขอให้|ขอ|ลอง|มา|เรา)\s*)*(?:(?:แบ่ง|แยก|จัด|ตั้ง|ทำ)\s*(?:งาน|เป็น|ออกเป็น|กัน|คน)?\s*(?:[2-6]|สอง|สาม|สี่|ห้า|หก)?\s*(?:ทีม|กลุ่ม|งาน)\s*(?:ทำงาน)?(?:พร้อมกัน|ไปพร้อมกัน|พร้อมกันเลย|กันเอง)?\s*)?'
SKILLS=[('จากรายการ|คั่นด้วย|ตัวพิมพ์|จัดรูปแบบ|คำนวณ|แปลงข้อมูล','เขียนโปรแกรม|โค้ด|คำนวณ|ข้อมูล|ทดสอบ'),('เว็บ|ค้น|อ่าน|หาข้อมูล','เว็บ|ค้น|ข้อมูล|วิจัย'),('โปรแกรม|เครื่องมือ|โค้ด','สร้าง|โค้ด|โปรแกรม|ซอฟต์แวร์'),
        ('ภาพ|วาด|คิวอาร์','วาด|ภาพ|กราฟิก'),('หนัง|ภาพยนตร์|วิดีโอ','ตัดต่อ|วิดีโอ|หนัง'),('สรุป|เอกสาร|เขียน|บทความ','เขียน|เนื้อหา|สรุป'),
        ('ตาราง|ยอด|เลข|คำนวณ|วิเคราะห์','ตาราง|บัญชี|วิเคราะห์|ข้อมูล')]
def split(brief):
    m=re.match(START,brief)
    body=brief[m.end():].strip(' ,ๆ')
    first=re.match(r'^(?:ให้)?(?:ทีม|กลุ่ม|งาน)\s*(?:ที่)?\s*(?:แรก|หนึ่ง|1)\s*',body)
    if not first and not re.search(r'แบ่ง|แยก|จัด|ตั้ง|พร้อมกัน',m[0]):return []
    if first:body=body[first.end():]
    parts=re.split(NEXT,body)
    parts=[re.sub(r'^(?:ช่วย|ให้|ไป|ทำหน้าที่|รับผิดชอบ|ทำงาน)\s*','',p.strip(' ,')).strip() for p in parts]
    if not (2<=len(parts)<=6 and all(len(p)>=3 for p in parts)):return []
    return parts

# Only split complete, independent owner requests. Later stages that transform
# earlier results (e.g. web -> program -> Excel) stay in one dependency graph.
JOIN=re.compile(r'แล้วก็|พร้อม(?:กัน)?กับ|อีก(?:อย่าง|งาน)(?:หนึ่ง)?(?:คือ)?|รวมทั้ง|นอกจากนี้|และ(?:ก็)?|กับ')
INTRO=re.compile(r'^(?:(?:ช่วย|รบกวน|ขอให้|ลอง|อยากได้|อยากให้|ต้องการ|ขอ|เรา|ผม|ฉัน|ให้|แยกกันทำ|แบ่งกันทำ|แบ่งงานกันเอง|แบ่งทีมกันเอง|แบ่งงานกันทำ)\s*){0,5}')
LITERAL=re.compile(r'(?:QR(?:\s*code)?|คิวอา(?:ร์)?(?:โค้ด)?)\s*(?:(?:สำหรับ|จาก|ของ|ข้อความ|ว่า|เป็น)\s*)*|จากข้อความ(?:ว่า)?|ข้อความว่า|เนื้อหาว่า|จากรายการ|รหัสต่อไปนี้|ข้อมูลคือ|ข้อมูลต่อไปนี้|กับข้อมูล|จากข้อมูลนี้|ตัวอย่างเช่น|คำว่า|ลองใช้กับ|ทดลองกับ',re.I)
INDIRECT=re.compile(r'(?:ข้อมูล|ข้อความ|ผลลัพธ์|หน้าเว็บ|ลิงก์|ตาราง|รหัส|เนื้อหา|ไฟล์|เว็บ|งาน|ผล|อัน)(?:ข้างต้น|เดียวกัน|ล่าสุด|ที่แล้ว|เมื่อกี้|ที่ได้|ก่อนหน้า|อันแรก|นั้น|เดิม)|จาก(?:ผล|สิ่ง|ที่|งาน)|โดยใช้|ต่อจาก|นำไป|อิงจาก|ตามที่|ข้างบน')
SENSITIVE=re.compile(r'กรอก|ช่อง|ฟอร์ม|กดส่ง|ยืนยันการส่ง|ส่งข้อมูล|กดซื้อ|โอนเงิน|ชำระ|ลงโปรแกรม|ติดตั้ง|ถอนการ|ดาวน์โหลด|อัปโหลด|เปรียบเทียบ|เทียบกัน|ทั้งสองเว็บ|ทั้งสองหน้า|สมัคร|ยกเลิก|ล็อกอิน|เข้าสู่ระบบ|สั่งซื้อ|ห้าม|อย่า(?:เพิ่ง|พึ่ง|ให้|เปิด|ส่ง|ทำ)|ไม่ต้อง|ไม่อยาก|ไม่ให้|ยังไม่|ถ้าให้|สมมติ|ขอถาม|ตัวอย่างเช่น|ทุกเช้า|ทุกวัน')
SHORT_END=re.compile(r'\s*(?:แล้ว|เสร็จแล้ว|จากนั้น|สุดท้าย)\s*รวม(?:กัน)?(?:เป็น|ไว้ใน)\s*(?:ชุด\s*เดี่?ยว(?:กัน)?|ไฟล์\s*เดี่?ยว|ซิป\s*เดี่?ยว|zip\s*เดี่?ยว)(?:ให้(?:ที|หน่อย|ด้วย)|นะ|ครับ|ค่ะ|ด้วย)?\s*$',re.I)

def _standalone(text,profile):
    """Return a self-contained job in a form the same single-order router accepts."""
    import packages
    text=INTRO.sub('',text.strip(' ,'),count=1)
    if not text or INDIRECT.search(text) or re.search(r'จาก(?:เว็บ|ลิงก์|บทความ)นี้',text):return None
    if re.match(r'^(?:ภาพหน้าเว็บ|ภาพหน้าจอเว็บ)',text):text='จับ'+text
    if re.match(r'^(?:ตาราง|ข้อมูล|ไฟล์\s*(?:excel|xlsx)).{0,42}?(?:จาก|ใน|บน)\s*(?:หน้า)?เว็บ',text,re.I):text='ดึง'+text
    if re.match(r'^(?:ไฟล์\s*(?:word|เวิร์ด|excel|เอ็กเซล)|เอกสาร\s*(?:word|เวิร์ด)|QR|คิวอา)',text,re.I):text='สร้าง'+text
    task=packages.classify(text)
    if task in ('convert','utility') and re.search(r'ไฟล์\s*[\wก-๙.-]+\.[a-z0-9]{1,6}(?=$|\s)',text,re.I):
        return text
    if task=='qr':
        try:value=packages.qr_text(text)
        except packages.PackageError:return None
        if re.fullmatch(r'(?:ข้อมูล|ข้อความ|หน้าเว็บ|ลิงก์|เว็บ|ไฟล์|ผล|ตาม)?(?:นี้|นั้น|เดิม|ให้ด้วย|ด้วย|เลย)',value):return None
        if re.match(r'^(?:ทำ|สร้าง|เจน|ออกแบบ|จัดทำ|วาด|ผลิต)',text):return text
        return None
    if task=='word' and re.search(r'(?:จากข้อความ(?:ว่า)?|ข้อความว่า|เนื้อหาว่า|จากไฟล์)\s*\S+',text):
        if re.match(r'^(?:ทำ|สร้าง|เขียน|จัดทำ|แปลง)',text):return text
    if task=='sheet' and re.search(r'จากไฟล์\s*[^ ]+?\.(?:csv|tsv)\b',text,re.I):return text
    if re.match(sites.READ,text) and sites.classify(text,profile) and sites.names_for(text,profile):
        return text
    if re.match(r'^(?:จัดรูปแบบ|คัด|แปลง|คำนวณ|นับ|หาจำนวน|หาผลรวม|แยก|เรียง|จัดเรียง|รวมยอด|ตัด|ลบรายการซ้ำ)',text):
        if re.search(r'(?:จากรายการ|รหัสต่อไปนี้|จากไฟล์|จากข้อความว่า|ข้อมูลคือ|จากข้อมูลนี้)\s*\S',text):return text
    if forge.classify(text)=='run_tool' and re.search(r'(?:กับ|จากไฟล์|จากข้อความว่า)\s*\S',text):return text
    return None

def independent(brief,profile):
    """A split can only use the owner's words. Never turn quoted contents into new actions."""
    if not JOIN.search(brief) or re.match(r'^(?:แก้|เปลี่ยน|ปรับ|เพิ่ม|จด|บันทึก|เขียนบท|เล่า|พูด|ตอบ|ทวน|สรุปงาน|อธิบาย|ทำไม|วิธี|สอน|ตัวอย่าง)',brief):
        return []
    if SENSITIVE.search(re.sub(r'\s+','',brief)):return []
    if brief.count('"')%2 or brief.count('“')!=brief.count('”'):return []
    mask=re.sub(r'"[^"]*"|“[^”]*”|https?://[^\s"“”]+',lambda m:'_'*len(m[0]),brief,flags=re.I)
    end=handoff.END.search(mask) or SHORT_END.search(mask)
    if end:mask=mask[:end.start()]
    # A conjunction is a candidate only if there is an actual new request.
    starts=[(m.start(),m.end()) for m in JOIN.finditer(mask)
            if re.match(r'(?:ทำ|จับ|เปิด|อ่าน|ดึง|เก็บ|สร้าง|คิด|ใช้|ลอง|คำนวณ|จัด|นับ|แปลง|คัด|หา|ช่วย|ขอ|ภาพ|ไฟล์|ตาราง|คิวอา|QR|เอกสาร|อยาก|ให้|แยก|เรียง|ตรวจ|ค้น|เข้า|สำรวจ|สรุป|ตัด|ลบรายการ)',mask[m.end():].lstrip(),re.I)]
    if not starts or len(starts)>18:return []
    pieces=[]
    last=0
    for index,(left,right) in enumerate(starts):
        stop=starts[index+1][0] if index+1<len(starts) else len(mask)
        prefix=mask[last:left]
        literal=LITERAL.search(prefix)
        # Do not interpret free-form text (including things to encode) as a command.
        # A delimited data list, or a fully quoted value, has a clear end.
        if literal:
            tail=prefix[literal.end():].strip()
            new_literal=bool(re.fullmatch(r'พร้อม(?:กัน)?กับ|อีก.*|แล้วก็',mask[left:right]) and
                             re.match(r'(?:ช่วย)?(?:ทำ|จัดทำ|สร้าง|ขอ)?\s*(?:QR|คิวอา|(?:ไฟล์|เอกสาร)\s*(?:word|เวิร์ด)).{0,14}?(?:จากข้อความ|ข้อความว่า)',mask[right:stop].strip(),re.I))
            if not (new_literal or re.fullmatch(r'_+',tail) or
                    (literal[0] in ('จากรายการ','รหัสต่อไปนี้') and re.fullmatch(r'[-A-Za-z0-9_., \t]+',tail))):
                break
        if not _standalone(brief[right:stop],profile):continue
        before=_standalone(brief[last:left],profile)
        if not before:continue
        pieces.append(before)
        last=right
    if not pieces or len(pieces)>=6:return []
    final=_standalone(brief[last:len(mask)],profile)
    if not final:return []
    pieces.append(final+(' แล้วรวมงานทุกทีมเป็นชุดเดียว' if end else ''))
    return pieces

def affinity(p,goal):
    score=2*len(projects.tokens(p['skill'])&projects.tokens(goal))
    semantic=re.sub('จับภาพหน้าเว็บ|ภาพหน้าเว็บ|แคปภาพเว็บ','เปิดเว็บ',goal)
    score+=sum(4 for task,skill in SKILLS if re.search(task,semantic) and re.search(skill,p['skill']))
    if p['name'] in goal[:25]:score+=16
    return score

def allocate(o,parts):
    workers=o.people()
    busy=[x['actor'] for x in o.roster.view()]+[j['staff'] for j in o.jobs() if j['state'] in ('run','queue')]
    teams=[[] for _ in parts]
    remaining=list(workers)
    # Fill the strongest matches across the whole group first, including explicit grants.
    pending=set(range(len(parts)))
    grants=[next((x.get('who') for x in o.profile().get('sites',[])
                  if x['name'] in g and sites.send_requested(g)),None) for g in parts]
    while pending:
        if not remaining:remaining=list(workers)
        def score(candidate):
            ix,p=candidate
            return (p['name']==grants[ix],affinity(p,parts[ix])-8*busy.count(p['name']),-ix,-p['id'])
        i,chosen=max(((i,p) for i in pending for p in remaining),key=score)
        remaining.remove(chosen)
        pending.remove(i)
        teams[i].append(chosen['name'])
    if len(workers)>len(parts):
        def complexity(i):
            brief=parts[i]
            if forge.classify(brief)=='program' or re.search('จากรายการ|จัดรูปแบบ|คั่นด้วย|วิเคราะห์|ทำหนัง|ตัดต่อ|เขียนโปรแกรม',brief):return 2
            if re.search('เว็บ|ตาราง|สรุป|รายงาน|หลายไฟล์|ทำเอกสาร',brief):return 1
            return 0
        # Reserve an independent colleague for each team before putting a third
        # worker on one branch. Allocate the best available pair globally.
        while remaining:
            def score(candidate):
                i,p=candidate
                return (len(teams[i])==1,complexity(i) if len(teams[i])==1 and len(remaining)<sum(len(g)==1 for g in teams) else 0,
                        affinity(p,parts[i])-6*len(teams[i])-5*busy.count(p['name']),-i,-p['id'])
            i,worker=max(((i,p) for i in range(len(parts)) for p in remaining),key=score)
            remaining.remove(worker)
            teams[i].append(worker['name'])
    return teams

def assign(o,brief,parts):
    parts,combine=handoff.split_last(parts)
    with o.intake():
        groups=allocate(o,parts)
        jobs=[]
        for i,(text,members) in enumerate(zip(parts,groups),1):
            jid=o.assign(text,group=members,staged=True)
            jobs.append(dict(number=i,job=jid,people=members))
        o.set('company/'+str(o.current),jobs)
        o.set('latest_company',str(o.current))
        if combine:lead=handoff.reserve(o,str(o.current),jobs)
    msg='แบ่ง '+str(len(jobs))+' ทีมแล้ว · '+' · '.join('ทีม '+str(x['number'])+' '+' กับ '.join(x['people']) for x in jobs)[:170]
    if combine:msg+=' · '+lead+' จะรวมไฟล์ให้เมื่อครบทุกทีม'
    o.reply(msg,remember=False)

def command(o,key):
    if handoff.command(o,key):return True
    if not re.match(r'^(?:ดูทุกทีม|ทุกทีมเป็นไง|สรุปทุกทีม|พักทุกทีม|ทำต่อทุกทีม|ดูงานทีม|เปิดงานทีม|พักทีม|ทำต่อทีม|ดูแผนทีม|ทีมไหนทำอะไร)',key):
        return False
    rows=o.get('company/'+o.get('latest_company',''),[])
    if not rows:
        o.reply('ยังไม่เคยแบ่งงานเป็นหลายทีม')
        return True
    number=next((v for n,v in NUMBERS.items() if key.endswith('ทีม'+n) or key.endswith('ทีมที่'+n)),None)
    if not number and 'ทุกทีม' not in key and 'ทีมไหน' not in key:
        o.reply('ขอหมายเลขทีม เช่น ดูงานทีมสอง')
        return True
    lines=[]
    for r in rows:
        if number and number!=r['number']:continue
        j=o.sql('SELECT * FROM jobs WHERE id=?',r['job'])[0]
        if number:o.last_seen=j['id']
        if key.startswith(('ดูงานทีม','เปิดงานทีม')):
            o.preview(j);return True
        if key.startswith('ดูแผนทีม'):
            import brain
            brain.tell(o,j);return True
        if key.startswith('พัก') and j['state'] in ('queue','run','deferred'):
            o.roster.invalidate(j['id'])
            j['detail']='พักงานแล้ว'
            o.sql("UPDATE jobs SET state='paused',detail=? WHERE id=?",j['detail'],j['id'])
        if key.startswith('ทำต่อ') and j['state'] in ('paused','blocked'):
            j['detail']='เข้าคิวทำต่อแล้ว'
            o.sql("UPDATE jobs SET state='queue',detail=? WHERE id=?",j['detail'],j['id'])
        lines.append("ทีม "+str(r['number'])+' · '+', '.join(r['people'])+f" · งาน {j['id']}\n"+j['brief'][:130]+'\n'+j['detail'])
    combined=handoff.latest(o) if not number else None
    if combined:
        if key.startswith('พัก') and combined['state'] in ('joining','queue','run','deferred'):
            o.roster.invalidate(combined['id'])
            o.sql("UPDATE jobs SET state='paused',detail='พักการรวมงาน' WHERE id=?",combined['id'])
        elif key.startswith('ทำต่อ') and combined['state'] in ('paused','blocked'):
            o.sql("UPDATE jobs SET state='joining',detail='กลับมารอรวมงาน' WHERE id=?",combined['id'])
    if not lines:o.reply('ยังไม่มีทีมที่ระบุ');return True
    total=len(lines)
    if combined:lines.append('งานรวม · '+handoff.latest(o)['detail'])
    o.state();o.wake.set()
    o.emit('preview',kind='text',title='งานของแต่ละทีม',body='\n\n'.join(lines))
    o.reply('ตรวจงานแล้ว '+str(total)+' ทีม',remember=False)
    return True
