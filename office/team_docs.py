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
    if not isinstance(rows,list) or not rows:raise ValueError('ต้องมีอย่างน้อยหนึ่งบท')
    seen={x.casefold() for x in previous}
    sections=[]
    for row in rows:
        if not isinstance(row,dict):raise ValueError('รูปแบบบทไม่ครบ')
        topic=re.sub(r'^(?:(?:บทที่|บท|ส่วนที่|chapter)\s*)?\d+\s*[:.\-–)]\s*','',clean(row.get('topic')),flags=re.I)
        if not topic or topic.casefold() in seen:raise ValueError('ต้องมีหัวข้อที่ต่างกันทุกบท')
        seen.add(topic.casefold())
        author=clean(row.get('author'))
        if author not in names:raise ValueError('เลือกผู้เขียนจากทีมที่ตกลงกันไว้')
        sections.append(dict(who=author,task=topic,section=True,tool='text',needs=[],deliver=False))
    return sections


def plan(team):
    names=list(team.d['pool'])
    editor=team.d['reviewer']
    if editor==team.lead and len(names)>1:editor=next(n for n in names if n!=team.lead)
    request=dict(goal=team.brief,roles=team.d['staffing'],offers=team.d['bids'])
    spec=('คุณเป็นบรรณาธิการ เลือกจำนวนบทตามเนื้อหาและโจทย์ ไม่ผูกจำนวนบทกับจำนวนคน '
          'ให้คนหนึ่งเขียนได้หลายบท คนตรวจหรือคนดูแลภาพรวมไม่จำเป็นต้องเขียนบท '
          'จัดสารบัญตามลำดับการใช้งาน ไม่ซ้ำกัน งานเขียนแต่ละบททำคู่ขนานได้ '
          'ไม่ต้องใส่เลขบท ใช้ชื่อที่อยู่ใน roles เท่านั้น ส่ง JSON '
          '{"title":"ชื่อเล่ม","sections":[{"author":"ชื่อคนเขียน","topic":"ชื่อบทสั้น ๆ"}]}')
    for attempt in range(3):
        with team.o.roster.perform(team.j,0,team.lead,'วางแผน','ออกแบบสารบัญและแบ่งหน้าที่',team.guard):
            answer=team.ask(team.lead,spec,json.dumps(request,ensure_ascii=False),3500)
        try:
            steps=allocate(answer,names,[])
            title=clean(answer.get('title'))
            if not title:raise ValueError('ต้องมีชื่อเล่ม')
            break
        except ValueError as err:
            if attempt==2:raise work.Blocked('ยังตกลงโครงเล่มไม่ได้ · '+str(err))
            request['fix']=str(err)
            team.report(team.lead,'ทวนแผนอีกครั้ง · '+str(err))
    team.checkpoint()
    if len(steps)>1:
        team.report(editor,'ตรวจสารบัญและแยกหัวข้อที่ทับซ้อนกัน')
        with team.o.roster.perform(team.j,0,editor,'ตรวจแผน','ทวนลำดับและความครอบคลุม',team.guard):
            revised=team.ask(editor,
                'ปรับสารบัญให้ครอบคลุมโจทย์ รวมบทที่ซ้ำ เพิ่มบทที่ขาด เปลี่ยนผู้เขียนได้ตามความเหมาะสม '
                'ใช้ชื่อใน roles เท่านั้น คนเดียวเขียนหลายบทได้ ห้ามใส่เลขบท '
                'ส่ง JSON {"sections":[{"author":"ชื่อ","topic":"ชื่อบทสั้น"}]}',
                json.dumps(dict(goal=team.brief,roles=team.d['staffing'],outline=answer['sections']),ensure_ascii=False),3500)
        try:steps=allocate(revised,names,[])
        except ValueError:team.report(editor,'สารบัญที่แก้ไม่ผ่านการตรวจ จึงใช้แผนเดิม')
    count=len(steps)
    steps.append(dict(tool='text',who=team.lead,task='รวมเล่มและตรวจลำดับเนื้อหา',manuscript=title,
                      needs=list(range(1,count+1)),deliver=True))
    team.d.update(lead=team.lead,reviewer=editor,steps=steps,checks=[])
    team.report(team.lead,'ทีม '+str(len(names))+' คน · แบ่งเขียน '+str(count)+' บท · '+title)


def assemble(team,step):
    parts=['# '+step['manuscript'],'## สารบัญ']
    entries=[]
    for n in step['needs']:
        source=team.d['done'][str(n)]
        path=team.resolve(source)
        if not path or not source['proof'] or (len(team.d['bids'])>1 and source['reviewer']==source['who']):
            raise work.Blocked('ต้องทวนต้นฉบับกับเพื่อนก่อนรวมเล่ม')
        text=path.read_text(encoding='utf8').strip()
        topic=team.d['steps'][n-1]['task']
        if not text:raise work.Blocked('ต้นฉบับว่าง')
        parts.append(f'{n}. {topic}')
        entries.append(f'## {n}. {topic}\n\n'+text)
    return '\n\n'.join(parts[:2]+['\n'.join(parts[2:])]+entries)+'\n'
