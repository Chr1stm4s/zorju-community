"""Editable six-page company brief composed locally, then published through Windows."""
import json,re,subprocess,time,zipfile
from pathlib import Path
from xml.sax.saxutils import escape
from xml.etree import ElementTree as ET
import file_exports as files,desktop_pilot as pilot,visual_pilot as visual,pilot_catalog,native_setup,window_vision
from desktop_pilot import require,Stop

def requested(text):
    return bool(re.search(r'(?i)powerpoint|pptx',text) and re.search(r'แนะนำบริษัท|แนะนำองค์กร|company profile',text,re.I))

# Source facts for the bundled product profile. The two examples are lab data, not business metrics.
FACTS=[
 'Zorju สร้างออฟฟิศ AI บน Windows ให้เจ้าของกิจการสั่งงานด้วยเสียงภาษาไทย',
 'เจ้าของร้านต้องการยอดขายวันนี้เป็นเงินและชื่อเมนูที่ทำรายได้มากที่สุด',
 'ทีมแบ่งงานกันได้ คนหนึ่งทำตารางใน Excel อีกคนใช้ผลจากไฟล์เขียนรายงาน Word',
 'ตัวอย่างข้อมูลร้านเครื่องดื่ม โกโก้ทำยอดขายสูงสุด 286 บาท จากยอดรวม 806 บาท',
 'จากการตรวจสต็อกตัวอย่าง คลิปหนีบกระดาษเหลือเพียง 12 ตัว น้อยที่สุดในบรรดาเครื่องเขียนทั้งหมด',
 'AI ประมวลผลบนเครื่องของเจ้าของ เจ้าของเลือกเปิดสิทธิ์ควบคุมจอเอง ลองเริ่มจากงานเล็กหนึ่งงาน']
PROMPT="""เขียนเนื้อหานำเสนอหนึ่งหน้าให้เจ้าของร้านอ่าน ภาษาพูดไทยแบบสุภาพและตรงประเด็น เขียนประโยคจริงให้ใช้ได้เลย ไม่ต้องสอนผู้นำเสนอ ใช้ข้อมูลของหน้านี้เท่านั้น ห้ามแต่งตัวเลข ห้ามใช้คำว่าพุ่งแรง ด่วน ทันที หรือคำโฆษณา
JSON {"title":"พาดหัวไม่เกิน 24 ตัวอักษร","line":"ประโยคขยายความไม่เกิน 38 ตัวอักษร","note":"บทพูดจริงสำหรับหน้านี้ 1 ประโยค"}
ไม่ใส่เลขหน้า ไม่ใส่อัญประกาศ ไม่ใช้คำเปรียบเปรย ไม่ใช้ชื่อบริษัทซ้ำถ้ามีโลโก้ ห้ามอ้างผลลัพธ์ที่ไม่มีหลักฐาน"""
DIRECTIONS=[
 'มีโลโก้ Zorju อยู่แล้ว พาดหัวสั้นอธิบายว่าเป็นทีม AI สำหรับร้านค้า บรรทัดรองบอกว่าพูดไทยเพื่อสั่งให้ทีมช่วยทำเอกสารได้',
 'เขียนเป็นคำพูดของเจ้าของร้าน แยกเป็นสองท่อน title ขอให้ช่วยรวมยอดขายวันนี้ ส่วน line ถามว่าเมนูไหนทำรายได้มากที่สุด ห้ามพูดถึงหน้าจอ',
 'พาดหัวเกี่ยวกับการแบ่งหน้าที่ของทีม AI บรรทัดรองอธิบายส่งยอดจาก Excel ไปทำรายงาน Word',
 'พาดหัวบอกว่าโกโก้ทำยอดขายสูงสุด บรรทัดรองต้องมี 286 บาท ไม่ต้องลิสต์ยอดอื่น มีตารางแล้ว',
 'พาดหัวบอกว่าคลิปเหลือน้อยที่สุด บรรทัดรองแนะนำให้ตรวจสต็อกก่อนสั่งเพิ่ม มีตารางแล้ว',
 'พาดหัวอธิบายว่าประมวลผล AI ในเครื่อง บรรทัดรองบอกว่าผู้ใช้เลือกเองว่าจะให้ AI ควบคุมจอเมื่อไร']
SECTIONS=['แนะนำบริษัท','ปัญหาที่ลูกค้าเจอ','สิ่งที่บริษัททำ','ตัวอย่างการใช้งาน','ประโยชน์ที่ได้รับ','ชวนทดลองใช้']

def validate(result,brand):
    slides=result.get('slides')
    require(isinstance(slides,list) and len(slides)==6,'ต้องมี 6 สไลด์')
    return {k:v for i,row in enumerate(slides,1) for k,v in validate_page(i,row,brand).items()}

def validate_page(i,row,brand):
    values={}
    require(isinstance(row,dict))
    for key,limit in [('title',40),('line',58),('note',450)]:
        text=row.get(key)
        require(isinstance(text,str) and 0<len(text.strip())<=limit and not re.search(r'[\x00-\x1f]|@@',text),
                'เขียน '+key+' ให้สั้นลง')
        text=text.strip().strip('“”"')
        if brand:text=re.sub(r'(?i)^zorju\s*[\s:–-]*','',text)
        if brand:text=re.sub('พุ่งแรงถึง|พุ่งสูงถึง|อย่างเร่งด่วน|เร่งด่วน|ด่วน|ได้ทันที|ทันที|ปลอดภัยแน่นอน','',text).strip()
        require(text and (key=='note' or not re.search(r'[:;!]',text)),'ตัดเครื่องหมายวรรคตอนออกจากพาดหัวและบรรทัดรอง')
        values[key+str(i)]=text
    if brand:
        numbers=set(re.findall(r'\d+',str(row)))
        require(numbers.issubset(set(re.findall(r'\d+',FACTS[i-1]))|{'1','2'}),'ใช้ตัวเลขเฉพาะที่ระบุในข้อมูล')

        if i==3:require('Excel' in str(row['title']+row['line']) and 'Word' in str(row['title']+row['line']),'ใช้คำว่า Excel และ Word ใน line ทั้งสองคำ')
        if i==4:require('โกโก้' in row['title'] and '286' in row['line'],'title ระบุโกโก้ line ระบุ 286 บาท')
        if i==5:require('คลิป' in row['title'],'title ต้องระบุคลิป')
    return values

def compose(team,who,apps,brand):
    names=[k for k,v in apps.items() if v[0]=='@windows']
    selection=team.ask(who,'Choose an installed editor for the requested slides. Only JSON {"app":"exact name from apps"}',
                       json.dumps(dict(goal=team.brief,apps=names),ensure_ascii=False),100)
    name=selection.get('app')
    require(isinstance(name,str) and name in names and apps[name][1]=='POWERPNT','ต้องใช้ PowerPoint บน Windows')
    rows=[]
    for i in range(6):
        team.guard()
        context=dict(topic=FACTS[i] if brand else team.brief,focus=(DIRECTIONS if brand else SECTIONS)[i])
        for attempt in range(3):
            row=team.ask(who,PROMPT,json.dumps(context,ensure_ascii=False),500)
            try:
                validate_page(i+1,row,brand)
                rows.append(row)
                break
            except Stop as exc:
                if attempt==2:raise
                context.update(previous=row,correction=str(exc))
    return name,validate(dict(slides=rows),brand)

def render(folder,values,brand):
    template=Path(__file__).resolve().with_name('bundled')/('Zorju.pptx' if brand else 'studio.pptx')
    target=files.destination(folder,'pptx')
    used=set()
    def fill(match):
        key=match[1]
        used.add(key)
        return escape(values[key])
    with zipfile.ZipFile(template) as src,zipfile.ZipFile(target,'x',zipfile.ZIP_DEFLATED) as out:
        for name in src.namelist():
            data=src.read(name)
            if re.fullmatch(r'ppt/(slides/slide|notesSlides/notesSlide)\d+\.xml',name):
                data=re.sub(r'@@([a-z]+\d+)@@',fill,data.decode()).encode()
                ET.fromstring(data)
            out.writestr(name,data)
    require(used==set(values) and files.verify('pptx',target.read_bytes())==6)
    return target

def run(team,who,folder):
    import desktop_actions as ui
    o=team.o
    text=team.brief
    extensions=files.formats(text)
    require(pilot.requested(text) and team.model and extensions and set(extensions)<=set(('pptx','pdf')))
    count=re.search(r'(\d+)\s*(?:สไลด์|หน้า|slides?)',text,re.I)
    require(not count or int(count[1])==6,'แม่แบบแนะนำบริษัทรองรับ 6 สไลด์')
    brand=bool(re.search('zorju',text,re.I))
    clean=re.sub('zorju','',files.SAVE.sub('',text),flags=re.I)
    require(not window_vision.DENY.search(clean) and not re.search(ui.BLOCK,clean,re.I) and len(text)<=1200)
    seq='desktop-attempt/'+str(team.j['id'])+'/'+str(team.j['rev'])
    require(not o.get(seq) and not o.get('pilot-scheduled/'+str(team.j['id'])),'ต้องสั่งงานใหม่โดยตรง')
    def guard():
        o.windows.check(team.guard)
        prefs=o.profile()
        require(all(prefs.get(k,True) is True for k in ('desktop_control','desktop_input','window_vision')),'ปิดสิทธิ์หน้าจออยู่')
    guard()
    team.report(who,'กำลังเรียบเรียงเนื้อหาและจัดหน้า 6 สไลด์')
    apps=visual.catalog(o)
    name,values=compose(team,who,apps,brand)
    draft=render(folder,values,brand)
    path,digest=pilot_catalog.verify(*apps[name][1:])
    require(not pilot_catalog.existing(path),'มีหน้าต่าง PowerPoint เปิดอยู่ กรุณาปิดก่อนสร้างชุดใหม่')
    desk=visual.Desktop()
    desk.trace('composition',app=name,slides=6,titles=[values['title'+str(i)] for i in range(1,7)])
    guard()
    o.set(seq,True)
    with native_setup.locked_file(path,digest):
        proc=subprocess.Popen([str(path),str(draft)],cwd=str(path.parent),stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
    session=(proc,path,digest)
    desk.started(name,session)
    time.sleep(3)
    guard()
    with desk.take():
        desk.focus(session)
        time.sleep(1)
        frame=visual.observe(desk,session)
        owner=desk.hwnd
        desk.trace('screen',app=name,frame=frame)
    method=files.decide(team,who,desk,frame,name,extensions)
    history=[]
    team.report(who,'กำลังบันทึกและตรวจจำนวนหน้าใน '+' และ '.join(extensions).upper())
    guard()
    with desk.take():
        desk.check()
        require(desk.hwnd==owner)
        current=visual.observe(desk,session)
        require(current['token']==frame['token'],'ภาพเอกสารเปลี่ยนไป จึงหยุดก่อนบันทึก')
        result=files.finish(desk,session,current,folder,extensions,method,guard,name,history,expected=6)
    if 'pptx' in extensions:
        delivered=folder/result['documents']['pptx']['filename']
        with zipfile.ZipFile(delivered) as saved:
            for i in range(1,7):
                slide=ET.fromstring(saved.read('ppt/slides/slide%d.xml'%i))
                body=''.join(el.text or '' for el in slide.findall('.//{*}t'))
                require(all(values[k+str(i)] in body for k in ('title','line')),'ข้อความสไลด์ไม่ตรงต้นฉบับ')
    path=folder/result['delivery']
    return path,'ตรวจเอกสารแนะนำบริษัทครบ 6 หน้า',dict(package='@studio',executables={name:digest},final=history[-1]['after'],actions=history,**result)
