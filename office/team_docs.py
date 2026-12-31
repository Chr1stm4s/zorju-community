"""A shared manuscript. The lead proposes its structure from the team's offers.
Only reviewed sections can be assembled. No language model rewrites the final copy.
"""
import json,re
import work


def requested(brief):
    return bool(re.search('แบ่งงาน|แบ่งกัน|ช่วยกัน|ร่วมกัน',brief)
                and re.search('คู่มือ|แผนงาน|รายงาน|เอกสาร|บทความ|แผนธุรกิจ',brief)
                and re.search('เล่มเดียว|ฉบับเดียว|ไฟล์เดียว',brief)
                and not re.search('ไม่ต้องแบ่ง|ไม่ต้องช่วย|ไม่ต้องใช้ทั้งทีม|คนเดียว|คำนวณ|ตาราง|แปลงไฟล์|จากรายการ|แยกไฟล์',brief))


def clean(value):
    return ' '.join(value.split())[:120] if isinstance(value,str) else ''


def body(result,topic):
    """Strip a model's redundant section heading before peer review and hashing."""
    first,_,rest=result.strip().partition('\n')
    heading=first.strip(' #*_\t')
    plain=re.sub(r'^(?:บทที่|บท|ส่วนที่|chapter)\s*\d+\s*[:.\-–)]?\s*','',heading,flags=re.I)
    plain=re.sub(r'^\d+[.)]\s*','',plain)
    if rest.strip() and (plain.strip(' *')==topic or re.match(r'^(?:บทที่|chapter)\s*\d+',heading,re.I)):
        result=rest.strip()
    return re.sub(r'(?m)^#{1,2} ', '### ',result.strip())


def allocate(result,names,previous):
    rows=result.get('sections')
    if not isinstance(rows,list) or len(rows)!=len(names):raise ValueError('ใช้จำนวนบทตามจำนวนรายชื่อให้ครบ')
    assigned=set()
    seen={x.casefold() for x in previous}
    sections=[]
    for row in rows:
        if not isinstance(row,dict):raise ValueError('รูปแบบบทไม่ครบ')
        topic=re.sub(r'^(?:(?:บทที่|บท|ส่วนที่|chapter)\s*)?\d+\s*[:.\-–)]\s*','',clean(row.get('topic')),flags=re.I)
        if not topic or topic.casefold() in seen:raise ValueError('ต้องมีหัวข้อที่ต่างกันทุกบท')
        seen.add(topic.casefold())
        author=clean(row.get('author'))
        if author not in names or author in assigned:raise ValueError('ใช้ชื่อตามที่ให้ คนละหนึ่งครั้งเท่านั้น')
        assigned.add(author)
        sections.append(dict(who=author,task=topic,section=True,tool='text',needs=[],deliver=False))
    return sections


def plan(team):
    names=list(team.d['bids'])
    editor=next((n for n in names if n!=team.lead and team.d['bids'][n]['review']),None)
    editor=editor or next(n for n in names if n!=team.lead)
    steps=[]
    title=''
    # Page the planning context, not the workforce. Retain the accepted order
    # and pass preceding topics into subsequent pages to prevent repeats.
    pages=[names[i:i+16] for i in range(0,len(names),16)]
    for number,page in enumerate(pages,1):
        offers=[dict(name=n,skill=team.staff[n]['skill'][:60],offer=team.d['bids'][n]['offer']) for n in page]
        previous=[s['task'] for s in steps]
        request=dict(goal=team.brief,authors=offers,count=len(page),page=number,pages=len(pages),
                     title=title,previous=previous[-32:])
        spec=('คุณเป็นบรรณาธิการ เลือกหัวข้อและแบ่งงานตามข้อเสนอและความถนัด '
              'ออกแบบสารบัญสำหรับผู้ใช้จริง มีลำดับต่อเนื่อง ไม่ซ้ำกัน แต่ละบทเขียนแยกกันได้ หากข้อเสนอซ้ำกันให้คิดบทใหม่เพื่อให้ครบเป้าหมาย ห้ามใส่เลขบทใน topic '
              'ห้ามเขียนเนื้อหาตอนนี้ ส่ง JSON {"title":"ชื่อเล่ม","sections":[{"author":"ชื่อจากรายชื่อ","topic":"ชื่อบทสั้นและเฉพาะเจาะจง"}]} '
              f'รอบนี้ต้องมี {len(page)} บท ใช้ชื่อจาก authors ทุกคน คนละหนึ่งบทเท่านั้น หัวข้อภาษาไทยไม่เกิน 55 ตัวอักษร')
        for attempt in range(3):
            with team.o.roster.perform(team.j,0,team.lead,'วางแผน','จัดลำดับบทและแบ่งหน้าที่',team.guard):
                answer=team.ask(team.lead,spec,json.dumps(request,ensure_ascii=False),max(900,140*len(page)))
            try:
                chapters=allocate(answer,page,previous)
                title=title or clean(answer.get('title'))
                if not title:raise ValueError('ต้องมีชื่อเล่ม')
                break
            except ValueError as err:
                if attempt==2:raise work.Blocked('ยังตกลงโครงเล่มไม่ได้ · '+str(err))
                request['fix']=str(err)
                team.report(team.lead,'ทวนแผนอีกครั้ง · '+str(err))
        # Read the whole outline before the team fans out. The editor can
        # replace overlapping assignments and restore chronological order.
        if len(page)>1:
            team.report(editor,'ตรวจสารบัญและแยกหัวข้อที่ทับซ้อนกัน')
            with team.o.roster.perform(team.j,0,editor,'ตรวจแผน','ทวนลำดับและความครอบคลุม',team.guard):
                revised=team.ask(editor,
                    'ทวนสารบัญของเพื่อนให้ครอบคลุมโจทย์ เรียงตามลำดับเวลาที่ผู้อ่านใช้งาน '
                    'หากหลายบททำเรื่องเดียวกัน เก็บหัวข้อนั้นบทเดียว และเปลี่ยนบทที่ซ้ำเป็นประเด็นสำคัญที่ขาด '
                    'คงรายชื่อผู้เขียนทุกคน ใช้คนละครั้งเท่านั้น ไม่ใส่เลขบท '
                    'ส่ง JSON {"sections":[{"author":"ชื่อเดิม","topic":"ชื่อบทสั้น"}]}',
                    json.dumps(dict(goal=team.brief,prior=previous[-32:],outline=answer['sections']),ensure_ascii=False),
                    max(900,140*len(page)))
            try:chapters=allocate(revised,page,previous)
            except ValueError:team.report(editor,'สารบัญที่แก้มีรายชื่อหรือหัวข้อไม่ครบ จึงใช้แผนเดิมที่ตรวจแล้ว')
        steps.extend(chapters)
        team.checkpoint()
    steps.append(dict(tool='text',who=team.lead,task='รวมเล่มและตรวจลำดับเนื้อหา',manuscript=title,
                      needs=list(range(1,len(steps)+1)),deliver=True))
    team.d.update(lead=team.lead,reviewer=editor,steps=steps,checks=[])
    team.report(team.lead,'ตกลงแบ่งกันเขียน '+str(len(names))+' บท · '+title)


def assemble(team,step):
    parts=['# '+step['manuscript'],'## สารบัญ']
    entries=[]
    for n in step['needs']:
        source=team.d['done'][str(n)]
        path=team.resolve(source)
        if not path or not source['proof'] or source['reviewer']==source['who']:
            raise work.Blocked('ต้องทวนต้นฉบับกับเพื่อนก่อนรวมเล่ม')
        text=path.read_text(encoding='utf8').strip()
        topic=team.d['steps'][n-1]['task']
        if not text:raise work.Blocked('ต้นฉบับว่าง')
        parts.append(f'{n}. {topic}')
        entries.append(f'## {n}. {topic}\n\n'+text)
    return '\n\n'.join(parts[:2]+['\n'.join(parts[2:])]+entries)+'\n'
