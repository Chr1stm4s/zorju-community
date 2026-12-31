"""Free registered packages and private, immutable runtime extensions. No command text from a model."""
from __future__ import annotations
import hashlib,importlib,io,json,os,re,shutil,subprocess,sys,tempfile,threading,time,zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree
import equipment,forge,projects,work,sheets
import desktop_actions,choose_tool,converters,procure,cli_skill,windows_apps,winrepo,free_catalog

@dataclass(frozen=True)
class App:
    label:str
    pattern:str
    package:str
    command:str
    version:str
    prefix:bytes
APPS={
    'xlsx':App('XlsxWriter',r'xlsxwriter|เอ็กซ์?เซล|เอ็กเซล|เอ็กซ์เซล|excel|xlsx','','','',b''),
    'ffmpeg':App('FFmpeg',r'ffmpeg|เอฟเอฟเอ็มเพ็ก|เอฟเอฟเอ็มเปก|ตัดต่อวิดีโอ','Gyan.FFmpeg','ffmpeg','-version',b'ffmpeg version'),
    'jq':App('jq',r'\bjq\b|เจคิว|จัด(?:รูปแบบ|ระเบียบ)\s*(?:ไฟล์)?\s*json','jqlang.jq','jq','--version',b'jq-'),
    'pandoc':App('Pandoc',r'pandoc|แพนด็อก|แพนดอก|เอกสาร\s*word','JohnMacFarlane.Pandoc','pandoc','--version',b'pandoc '),
    'rg':App('ripgrep',r'ripgrep|ริปเกรป|ค้นข้อความในโครงการ','BurntSushi.ripgrep.MSVC','rg','--version',b'ripgrep '),
    'qr':App('Segno',r'segno|คิวอาร์|คิวอา|\bqr(?:\s*code)?\b|คิวอาร์โค้ด','','','',b''),
}
WHEEL='segno-1.6.6-py3-none-any.whl'
QR_HASH='28c7d081ed0cf935e0411293a465efd4d500704072cdb039778a2ab8736190c7'
JQ_HASH='a6fc67fedaf9128a3309a1e2ebb8b986aeccf70122ee46d2cb4849e423f0c627'
BOOK='xlsxwriter-3.3.7-py3-none-any.whl'
BOOK_HASH='84de3a3305e003b4d5a8dfaa48af9b62dc0f3c8a216bda967d032e9e6ec738ae'
GATES={k:threading.Lock() for k in APPS}
MANAGER_LOCK=threading.Lock()
FLAGS=getattr(subprocess,'CREATE_NO_WINDOW',0)
INSTALL=r'^(?:ช่วย|ขอ|ลอง|รบกวน|ให้)?\s*(?:ติดตั้ง|ลงโปรแกรม|เช็กโปรแกรม|ตรวจโปรแกรม|ตรวจเครื่องมือ|เตรียมโปรแกรม|ลงเครื่องมือ)'
class PackageError(work.Blocked):pass
def identify(text):
    return next((k for k,app in APPS.items() if re.search(app.pattern,text,re.I)),None)
def classify(brief):
    if desktop_actions.START.match(brief) or desktop_actions.pilot.requested(brief):return "desktop"
    head=cli_skill.heading(brief)
    if windows_apps.ORDER.search(head) or windows_apps.clr.LIB_ORDER.match(head):return 'install'
    # A description of a capability is not an instruction to transform someone's files.
    if choose_tool.requested(head) or re.search(INSTALL,head):
        has_input=head!=brief.strip() or re.search(r'\.[a-zA-Z0-9]{1,6}(?![a-zA-Z0-9_.-])',head)
        if not has_input or choose_tool.no_install(head) or re.search(choose_tool.FIND_ONLY,head):return 'install'
    if converters.detect(brief):return 'convert'
    if cli_skill.requested(brief):return 'utility'
    if re.search(INSTALL,brief) or choose_tool.requested(brief):return 'install'
    if sheets.requested(brief):return 'sheet'
    if re.search(r'(?:ทำ|ขอ|สร้าง|แปลง|เจน|ออกแบบ|จัดทำ|วาด|ผลิต)\s*(?:ภาพ|รูป|เป็น|รหัส|ตัว)?\s*(?:QR(?:\s*code)?|คิวอา(?:ร์)?(?:โค้ด)?)',brief,re.I):return 'qr'
    if re.search(r'(?:จัด(?:ระเบียบ|รูปแบบ)|เรียง|ตรวจรูปแบบ)\s*(?:ไฟล์)?\s*json',brief,re.I):return 'json'
    if re.search(r'(?:แปลง|บันทึก|ส่งออก|เขียน|สร้าง|ทำ|ขอ|สรุป|รายงาน|เป็น|รวม|ส่ง).{0,260}(?:ไฟล์เวิร์ด|เอกสารเวิร์ด|ไฟล์\s*word|เอกสาร\s*word|\.docx|\bdocx\b)',brief,re.I):return 'word'
    if re.search('ค้นข้อความในโครงการ|ค้นคำในไฟล์',brief):return 'find_text'
def hexdigest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def verified(path,checksum):
    return projects.safe(path) and path.is_file() and hexdigest(path)==checksum
def manager():
    exe=Path(os.environ.get('LOCALAPPDATA',''))/'Microsoft/WindowsApps/winget.exe'
    if not exe.is_file():raise PackageError('ไม่พบ WinGet ของ Windows บนเครื่องนี้')
    return str(exe)
def manage(args):
    with MANAGER_LOCK:
        try:
            subprocess.run([manager(),*args,'--source','winget','--exact','--disable-interactivity',
                             '--accept-source-agreements','--accept-package-agreements'],check=True,
                            timeout=500,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                            creationflags=FLAGS)
        except (OSError,subprocess.SubprocessError) as exc:raise PackageError('WinGet ไม่ได้ติดตั้งสำเร็จ ตรวจเครือข่ายและสิทธิ์บัญชีแล้วบอกให้ทำต่อ') from exc

def registered(key):
    app=APPS[key]
    if key=='ffmpeg' and equipment.find():return Path(shutil.which('ffmpeg'))
    local=Path(os.environ.get('LOCALAPPDATA',str(Path.home())))
    base=local/'Microsoft/WinGet/Packages'
    if key=='pandoc':
        for root in (local,local/'Programs',Path(os.environ.get('ProgramFiles','C:/Program Files'))):
            p=root/'Pandoc/pandoc.exe'
            if p.is_file():return p
    for folder in base.glob(app.package+'_*'):
        if not folder.is_dir():continue
        for exe in folder.rglob('*.exe'):
            if exe.stem.casefold() in (app.command,'jq-windows-amd64' if key=='jq' else '') and projects.safe(exe):
                return exe
    return None

def execute(args,data=b'',timeout=40):
    try:
        return subprocess.run([str(v) for v in args],input=data,timeout=timeout,check=True,
                   stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=FLAGS).stdout
    except (OSError,subprocess.SubprocessError) as e:raise PackageError('เครื่องมืออ่านข้อมูลนี้ไม่ได้ ตรวจรูปแบบข้อมูลต้นฉบับ') from e

def version(key,path):
    app=APPS[key]
    result=execute([path,app.version],timeout=12)
    if not result.startswith(app.prefix):raise PackageError('โปรแกรมที่พบไม่ตรงกับ '+app.label)
    if key=='jq' and execute([path,'-c','.a+1'],b'{"a":41}').strip()!=b'42':raise PackageError('ทดสอบ jq ไม่ผ่าน')
    if key=='rg' and execute([path,'--no-config','-F','-e','Zorju','-'],b'Zorju\n').strip()!=b'Zorju':
        raise PackageError('ทดสอบ ripgrep ไม่ผ่าน')
    return result.decode('utf8','replace').splitlines()[0][:90]

def bundled(key,dest,guard):
    filename,checksum,module,expected={
        'qr':(WHEEL,QR_HASH,'segno','1.6.6'),
        'xlsx':(BOOK,BOOK_HASH,'xlsxwriter','3.3.7')}[key]
    target=dest/filename
    if not target.exists():
        packaged=Path(__file__).resolve().with_name('bundled')/filename
        if not verified(packaged,checksum):raise PackageError('แพ็กเกจในตัวติดตั้งไม่ผ่านการตรวจ')
        guard()
        work.atomic(target,packaged.read_bytes())
    if not verified(target,checksum):raise PackageError('ไฟล์ส่วนเสริมเปลี่ยนหลังติดตั้ง')
    try:
        sys.path.insert(0,str(target))
        lib=importlib.import_module(module)
        if lib.__version__!=expected:raise PackageError('เปิดส่วนเสริมผิดรุ่น')
        if key=='qr' and not lib.make_qr('Zorju').matrix:raise PackageError('เปิด Segno ไม่ได้')
        if key=='xlsx':
            f=io.BytesIO()
            with lib.Workbook(f,dict(in_memory=True)) as workbook:
                workbook.add_worksheet().write_string(0,0,'Zorju')
            if not zipfile.is_zipfile(f):raise PackageError('ทดลองสร้างตารางไม่ผ่าน')
        return lib
    except ImportError as e:raise PackageError('เปิดส่วนเสริม '+APPS[key].label+' ไม่สำเร็จ') from e
    finally:sys.path.remove(str(target))

def portable_jq(dest,allowed,guard):
    target=dest/'jq.exe'
    if not target.exists():
        if not allowed:raise PackageError('ยังไม่มี jq เปิดสิทธิ์ดาวน์โหลดเครื่องมือฟรีในตั้งค่าแล้วบอกให้ทำต่อ')
        with tempfile.TemporaryDirectory(dir=dest) as tmp:
            guard()
            manage(['download','--id',APPS['jq'].package,'--version','1.8.2','--architecture','x64',
                    '--download-directory',tmp])
            files=list(Path(tmp).glob('*.exe'))
            if len(files)!=1 or not verified(files[0],JQ_HASH):raise PackageError('แพ็กเกจ jq ไม่ตรงรุ่น จึงไม่ติดตั้ง')
            guard();work.atomic(target,files[0].read_bytes())
    if not verified(target,JQ_HASH):raise PackageError('ไฟล์ jq เปลี่ยนหลังติดตั้ง')
    return target

class Rack:
    def __init__(self,office):
        self.o=office
        self.root=office.root/'Extensions'
        office.sql("""CREATE TABLE IF NOT EXISTS installations(
            id INTEGER PRIMARY KEY,job INTEGER,employee TEXT,app TEXT,method TEXT,stamp INTEGER,result TEXT,version TEXT)""")
        office.sql("UPDATE installations SET result='interrupted' WHERE result='starting'")
    def status(self):
        return self.o.sql("""SELECT app,method,result,version,employee FROM installations
           WHERE id IN (SELECT max(id) FROM installations GROUP BY app) ORDER BY id DESC""")

    def get(self,key,actor,job,progress,guard,windows=False,check_only=False):
        if key not in APPS:raise PackageError('ยังไม่รู้จักแพ็กเกจนี้ ลองพูดว่า ดูโปรแกรมที่ลงได้')
        app=APPS[key]
        with GATES[key]:
            guard()
            profile=self.o.profile()
            allow_windows=key in profile.get('windows',[]) or (key=='ffmpeg' and profile.get('install') is True)
            allow_private=profile.get('portable') is True
            dest=self.root/key
            for p in (self.root,dest):
                if p.is_symlink() or (p.exists() and not projects.safe(p)):raise PackageError('ตำแหน่งส่วนเสริมอยู่นอกออฟฟิศ')
            dest.mkdir(exist_ok=True,parents=True)
            internal=key in ('qr','xlsx')
            if internal and windows:raise PackageError(app.label+' ใช้เป็นส่วนเสริมส่วนตัวในออฟฟิศนี้ได้')
            path=None if internal else registered(key)
            private=(internal or (key=='jq' and not windows and path is None and (allow_private or not allow_windows or (dest/'jq.exe').exists())))
            mode='private' if private else 'existing' if path else 'windows'
            if check_only and not path:
                offline={'qr':WHEEL,'xlsx':BOOK,'jq':'jq.exe'}.get(key)
                if not (private and offline and (dest/offline).is_file()):raise PackageError('ยังไม่ได้ติดตั้ง '+app.label)
            with self.o.lock:
                row=self.o.db.execute("INSERT INTO installations(job,employee,app,method,stamp,result) VALUES(?,?,?,?,?,'starting')",
                    (job,actor,key,mode,time.time_ns())).lastrowid
            try:
                if internal:
                    progress('กำลังตรวจและเปิดส่วนเสริม '+app.label+' ในเครื่อง')
                    path=bundled(key,dest,guard)
                    info=app.label+' '+path.__version__
                else:
                    if private:
                        progress('กำลังตรวจ jq สำหรับออฟฟิศนี้')
                        path=portable_jq(dest,allow_private and self.o.profile().get('portable') is True and not check_only,guard)
                    if not path:
                        if not allow_windows:raise PackageError('ยังไม่ได้เปิดสิทธิ์ติดตั้ง '+app.label+' บน Windows ตั้งค่าสิทธิ์แล้วบอกให้ทำต่อ')
                        progress('กำลังติดตั้ง '+app.label+' ฟรีผ่าน WinGet ในบัญชี Windows นี้')
                        guard()
                        chosen=self.o.profile()
                        if check_only or not (key in chosen.get('windows',[]) or (key=='ffmpeg' and chosen.get('install') is True)):
                            raise PackageError('ไม่ได้อนุญาตให้ลงโปรแกรมนี้ใน Windows')
                        manage(['install','--id',app.package,'--scope','user','--silent','--no-upgrade'])
                        guard()
                        path=registered(key)
                        if not path:raise PackageError('ยังเปิด '+app.label+' ไม่ได้หลังติดตั้ง ขอให้ตรวจโปรแกรมในบัญชีนี้')
                    info=version(key,path)
                    if key=='ffmpeg':equipment.media(False,progress)
                guard()
                self.o.sql("UPDATE installations SET result='verified',version=? WHERE id=?",info,row)
                return path,info,mode
            except BaseException:
                self.o.sql("UPDATE installations SET result='blocked' WHERE id=?",row)
                raise

KINDS={'desktop':'ควบคุมหน้าต่าง Windows','utility':'เรียนวิธีใช้โปรแกรม','convert':'ตรวจและแปลงข้อมูล','sheet':'จัดทำตาราง Excel','install':'จัดเตรียมโปรแกรม','qr':'สร้างคิวอาร์','json':'จัดรูปแบบข้อมูล','word':'สร้างไฟล์ Word','find_text':'ค้นข้อความในโครงการ'}
MATCH={'desktop':'โปรแกรม|เครื่องมือ','utility':'ข้อมูล|โปรแกรม','convert':'ข้อมูล|ทดสอบ|โปรแกรม','sheet':'ข้อมูล|ตาราง|วิเคราะห์|เอกสาร','install':'โปรแกรม|เครื่องมือ','qr':'ออกแบบ|ภาพ','json':'ข้อมูล|คำนวณ|โปรแกรม',
       'word':'เขียน|เอกสาร','find_text':'ค้น|ข้อมูล'}
def plan(team):
    brief=team.brief
    kind=team.j['kind']
    people=team.helpers()
    if kind=='utility':return cli_skill.plan(team,people)
    if kind=='install':choose_tool.validate(brief)
    steps=[]
    if kind=='word' and not re.search(r'จากไฟล์|จากงาน|จากข้อความ|ข้อความว่า|เนื้อหาว่า|มีข้อความว่า',brief):
        steps.append(dict(who=people[0],tool='text',task='เขียนเนื้อหาเอกสารให้ครบตามโจทย์ ส่งเป็นข้อความให้เพื่อนทำ Word',needs=[],deliver=False))
    task=KINDS[kind]
    if kind=='convert':
        rule=converters.RECIPES.get(converters.detect(brief))
        if rule:task=rule.title
    elif kind=='install' and choose_tool.searching(brief):
        task='ค้นหาโปรแกรมฟรี'
    steps.append(dict(who=people[len(steps)%len(people)],tool=kind,task=task,needs=list(range(1,len(steps)+1)),deliver=True))
    team.arrange(steps,['ตรวจโปรแกรมก่อนเปิดใช้','เปิดผลลัพธ์ทวนหลังทำเสร็จ'])

def docx(text,pictures=None):
    from xml.sax.saxutils import escape
    # A useful offline fallback for plain documents. No macros, links or external resources.
    parts=[]
    rows=text.splitlines()
    drawings=[]
    pictures=pictures or {}
    for index,line in enumerate(rows):
        image=pictures.get(index)
        if image and image.startswith(b'\x89PNG\r\n\x1a\n') and len(image)>=24:
            width=int.from_bytes(image[16:20],'big')
            height=int.from_bytes(image[20:24],'big')
            if 0<width<20000 and 0<height<20000:
                scale=min(5200000/width,3000000/height,13500)
                cx,cy=int(width*scale),int(height*scale)
                drawings.append(image)
                key=len(drawings)
                parts.append(f"""<w:p><w:pPr><w:keepNext/><w:jc w:val="center"/></w:pPr><w:r><w:drawing>
<wp:inline xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{key}" name="ภาพตัวอย่าง {key}"/>
<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic>
<pic:nvPicPr><pic:cNvPr id="{key}" name="preview{key}.png"/><pic:cNvPicPr/></pic:nvPicPr>
<pic:blipFill><a:blip r:embed="rId{key}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>
<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>
</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>""")
        title=index==0 and len(line)<125 and len(rows)>1
        result=line.startswith('ผลที่ตรวจแล้ว')
        team=bool(re.match(r'ทีม \d+    ',line))
        label=team or bool(re.match(r'^(?:#+ |\d+\. https://)',line))
        stamp=line.startswith(('เก็บข้อมูลเมื่อ','ไฟล์แนบ   '))
        size=40 if title else 31 if result else 26 if label else 20 if stamp else 24
        colour='164F48' if title or result else 'A96029' if label else '60716C' if stamp else '2C3F42'
        line=escape(''.join(c for c in line if ord(c)>=32))
        effect='<w:b/><w:bCs/>' if title or result or label else ''
        bg='<w:shd w:fill="E8F4ED"/>' if result else ''
        rule='<w:pBdr><w:bottom w:val="single" w:sz="14" w:space="8" w:color="CE9054"/></w:pBdr>' if title else ''
        gap='<w:spacing w:after="180" w:before="140" w:line="325" w:lineRule="auto"/>' if title or result else '<w:spacing w:after="80" w:line="335" w:lineRule="auto"/>'
        if team:rule='<w:keepNext/>'+('<w:pageBreakBefore/>' if not line.startswith('ทีม 1 ') else '')+rule
        indent='<w:ind w:left="170" w:right="170"/>' if result else ''
        parts.append(f'<w:p><w:pPr>{rule}{bg}{gap}{indent}</w:pPr><w:r><w:rPr><w:rFonts w:ascii="Leelawadee UI" w:hAnsi="Leelawadee UI" w:cs="Leelawadee UI"/>{effect}<w:color w:val="{colour}"/><w:sz w:val="{size}"/><w:szCs w:val="{size}"/><w:lang w:val="en-US" w:bidi="th-TH"/></w:rPr><w:t xml:space="preserve">{line}</w:t></w:r></w:p>')
    f=io.BytesIO()
    with zipfile.ZipFile(f,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml','<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr('_rels/.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        if drawings:
            links=[]
            for i,data in enumerate(drawings,1):
                z.writestr(f'word/media/preview{i}.png',data)
                links.append(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/preview{i}.png"/>')
            z.writestr('word/_rels/document.xml.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+''.join(links)+'</Relationships>')
        z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+''.join(parts)+'<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1370" w:right="1370" w:bottom="1370" w:left="1370" w:header="600" w:footer="600" w:gutter="0"/></w:sectPr></w:body></w:document>')
    return f.getvalue()

def word_text(path):
    with zipfile.ZipFile(path) as z:
        if z.getinfo('word/document.xml').file_size>10_000_000:raise PackageError('เอกสาร Word ใหญ่เกินขนาด')
        xml=ElementTree.fromstring(z.read('word/document.xml'))
        return '\n'.join(''.join(t.text or '' for t in p.findall('.//{*}t')) for p in xml.findall('.//{*}p'))

def qr_text(brief):
    parts=re.split(r'(?:QR(?:\s*code)?|คิวอา(?:ร์)?(?:โค้ด)?)\s*(?:(?:สำหรับ|จาก|ของ|ให้|ไปที่|ลิงก์|ลิงค์|ข้อความ|ว่า|เป็น)\s*)*',brief,maxsplit=1,flags=re.I)
    v=parts[-1].strip(' "“”') if len(parts)>1 else ''
    if not v or len(v.encode('utf8'))>1600:raise PackageError('ขอข้อมูลสำหรับคิวอาร์ เช่น สร้างคิวอาร์จากข้อความว่า สวัสดี')
    return v

def verify_qr(path,expected):
    """Decode the saved PNG with a reader independent of the writer, including Thai UTF-8 bytes."""
    from PIL import Image
    import zxingcpp
    try:
        with Image.open(path,formats=['PNG']) as image:
            if image.width!=image.height or image.width>2048:raise ValueError('dimensions')
            result=zxingcpp.read_barcode(image,formats=zxingcpp.BarcodeFormat.QRCode)
    except (ValueError,RuntimeError,OSError,Image.DecompressionBombError) as exc:
        raise PackageError('เปิดภาพคิวอาร์เพื่อตรวจไม่ได้') from exc
    if not result or not result.valid or result.bytes!=expected.encode('utf8'):
        raise PackageError('สแกนคิวอาร์แล้วได้ข้อความไม่ตรงกับต้นฉบับ')
    return dict(ok=True,proof='สแกนภาพที่บันทึกแล้วได้ข้อความตรงกับต้นฉบับทุกตัวอักษร')

def json_data(team):
    brief=team.brief
    if 'ไฟล์' in brief and re.search(r'[\w-]+\.json\b',brief,re.I):return forge.from_file(team.o,brief)
    tail=re.split('json',brief,maxsplit=1,flags=re.I)[-1].strip()
    start=re.search(r'[\[{]',tail)
    if not start:raise PackageError('ขอข้อความ JSON หรือชื่อไฟล์ในโครงการ')
    return tail[start.start():]

def get_text(team,s):
    if s['needs']:
        part=team.resolve(team.d['done'][str(s['needs'][-1])])
        if not part or part.suffix not in ('.txt','.md','.csv','.json','.yaml'):raise PackageError('ต้องใช้เอกสารแบบข้อความ')
        return part.read_text(encoding='utf-8-sig')
    if 'จากไฟล์' in team.brief:return forge.from_file(team.o,team.brief)
    if 'จากงาน' in team.brief and team.previous:return team.previous
    value=re.split(r'จากข้อความ(?:ว่า)?|ข้อความว่า|เนื้อหาว่า',team.brief,maxsplit=1)[-1].strip()
    if len(value)>1 and (value[0],value[-1]) in [('"','"'),('“','”')]:return value[1:-1]
    return value

def produce(team,s,folder,who):
    tool=s['tool'];o=team.o
    info='';kind='';key=''
    def prepare(which,win=False,check_only=False):
        nonlocal key,info,kind
        key=which
        path,info,kind=o.rack.get(key,who,team.j['id'],lambda msg:team.report(who,msg),team.guard,win,check_only)
        return path
    if tool=='desktop':return desktop_actions.produce(team,s,folder,who)
    if tool=='utility':return cli_skill.produce(team,s,folder,who)
    if tool=='convert' or s.get('functional'):return procure.execute(team,s,folder,who)
    if tool=='install':
        which=identify(team.brief)
        win=bool(re.search(r'windows|วินโดวส์|วินโดว์|ลงเครื่อง|ทั้งเครื่อง',team.brief,re.I))
        check_only=bool(re.search(r'เช็ก|ตรวจ|ไม่ต้องติดตั้ง|ห้ามติดตั้ง',team.brief))
        settings=o.profile()
        system_grant=which in settings.get('windows',[]) or (which=='ffmpeg' and settings.get('install') is True)
        built_in=which in ('xlsx','qr') or (which=='jq' and settings.get('portable') is True)
        if windows_apps.request(team.brief) and (not system_grant or choose_tool.searching(team.brief) or windows_apps.whole_machine(team.brief)):
            return windows_apps.produce(team,s,folder,who)
        if choose_tool.searching(team.brief) or not which or (not win and not (built_in or system_grant) and
            settings.get('auto_tools',True) and not registered(which)):
            try:return procure.execute(team,s,folder,who)
            except free_catalog.NoMatch:
                if (re.search(choose_tool.CHECK,team.brief) or not o.windows.allowed() or
                    re.search(winrepo.NEGATIVE+'|พกพา|portable',team.brief,re.I)):raise
                team.report(who,'ไม่พบแบบพกพาที่ตรงงาน จะตรวจรุ่นติดตั้งจากเว็บผู้พัฒนา')
                return windows_apps.produce(team,s,folder,who)
        prepare(which,win,check_only)
        mode={'private':'พร้อมใช้ในออฟฟิศนี้','windows':'ติดตั้งในบัญชี Windows แล้ว','existing':'พบโปรแกรมเดิม'}[kind]
        msg=mode+' · '+info
        result=work.atomic(folder/'program.txt',msg+'\nตรวจเปิดใช้งานแล้วโดย '+who)
    elif tool=='sheet':
        parts=sheets.inputs(team,s)
        lib=prepare('xlsx')
        result=work.atomic(folder/'tables.xlsx',sheets.write(lib,parts))
        count=sheets.verify(result,parts)
        msg=f'ทำ Excel แล้ว {len(parts)} ตาราง รวม {count} แถวพร้อมหัวตาราง'
    elif tool=='qr':
        lib=prepare('qr')
        data=qr_text(team.brief)
        qr=lib.make_qr(data,error='M',encoding='utf-8',eci=not data.isascii())
        out=io.BytesIO()
        qr.save(out,kind='png',scale=11,border=4)
        result=work.atomic(folder/'QR.png',out.getvalue())
        msg='สร้างคิวอาร์แล้ว · '+data[:68]
    elif tool=='word':
        text=get_text(team,s)
        if not text.strip():raise PackageError('ยังไม่มีเนื้อหาเอกสาร')
        try:
            toolpath=prepare('pandoc')
            data=execute([toolpath,'--sandbox','--from=plain','--to=docx','--output=-'],text.encode('utf8'))
        except PackageError:
            team.report(who,'ใช้ตัวเขียนเอกสารในเครื่องแทน Pandoc')
            data=docx(text)
            info='Zorju Word';kind='builtin'
        result=work.atomic(folder/'document.docx',data)
        msg='สร้างเอกสาร Word แล้วด้วย '+info
    elif tool=='json':
        raw=json_data(team)
        try:
            original=json.loads(raw)
            out=json.dumps(original,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)
        except (ValueError,RecursionError) as exc:raise PackageError('ต้นฉบับ JSON ยังไม่ครบ') from exc
        try:
            toolpath=prepare('jq')
            formatted=execute([toolpath,'-S','.'],raw.encode('utf8')).decode('utf8')
            if json.loads(formatted)!=original:raise PackageError('ข้อมูลเปลี่ยนหลังจัดรูปแบบ')
            out=formatted
        except (PackageError,ValueError):
            team.report(who,'ใช้ตัวจัดข้อมูลในเครื่องแทน jq')
            info='Zorju JSON';kind='builtin'
        result=work.atomic(folder/'data.json',out)
        msg='จัดข้อมูลและตรวจว่าเนื้อหาเดิมยังครบด้วย '+info
    elif tool=='find_text':
        query=re.split('ค้นข้อความในโครงการ|ค้นคำในไฟล์',team.brief,maxsplit=1)[-1].strip()
        query=re.sub(r'^(?:คำว่า|ข้อความว่า|ว่า)\s*','',query).strip(' "“”')
        if not 1<=len(query)<=100:raise PackageError('ขอข้อความสั้น ๆ ที่ต้องการค้น')
        try:binary=prepare('rg')
        except PackageError:binary=None;info='Zorju Search';kind='builtin'
        report=[]
        for base,p in projects.sources(o.profile().get('roots','')):
            team.guard()
            if p.stat().st_size>1024*1024:continue
            try:text=p.read_text(encoding='utf-8-sig')
            except (OSError,UnicodeError):continue
            if re.search(r'password\s*[:=]|-----BEGIN |(?:key|secret|token)\s*[:=]|รหัสผ่าน',text,re.I):continue
            if query.casefold() not in text.casefold():continue
            if binary:
                try:found=execute([binary,'--no-config','-F','-i','-n','-e',query,'-'],text.encode()).decode().splitlines()
                except PackageError:found=[]
            else:found=[]
            if not found:found=[f'{i}: {line}' for i,line in enumerate(text.splitlines(),1) if query.casefold() in line.casefold()]
            report.extend(f'{base.name}/{p.relative_to(base)} · {line[:480]}' for line in found[:100])
            if len(report)>400:break
        msg='พบข้อความ '+str(len(report))+' ตำแหน่งในแฟ้มที่เปิดอ่านได้'
        result=work.atomic(folder/'matches.txt',msg+'\n'+'\n'.join(report))
    else:raise PackageError('ไม่พบวิธีใช้โปรแกรมที่ขอ')
    work.atomic(folder/'tool-use.json',json.dumps(dict(tool=tool,app=key,version=info,mode=kind,
        hash=hexdigest(result)),ensure_ascii=False))
    return result,msg

def review(team,s,path):
    evidence=json.loads((path.parent/'tool-use.json').read_text(encoding='utf8'))
    if hexdigest(path)!=evidence['hash'] or not path.stat().st_size:raise PackageError('ไฟล์หลังเปิดโปรแกรมเปลี่ยนไป')
    if evidence.get('mode')=='desktop' and s['tool']=='desktop':return desktop_actions.review(team,evidence)
    if evidence.get('mode')=='verified-language' and s['tool']=='install':
        import runtime_order
        return runtime_order.review(team,evidence)
    if evidence.get('mode') in ('windows-verified','windows-search'):return windows_apps.review(team,s,path,evidence)
    if evidence.get('mode') in ('catalog','portable'):return procure.check(team,s,path,evidence)
    if s['tool']=='sheet':
        count=sheets.verify(path,sheets.inputs(team,s))
        return dict(ok=True,proof=f'เปิด Excel แล้ว ทวนข้อมูลทุกช่องรวม {count} แถวกับต้นฉบับ')
    if s['tool']=='json' and json.loads(path.read_text(encoding='utf8'))!=json.loads(json_data(team)):
        raise PackageError('ข้อมูลที่จัดรูปแบบไม่ตรงกับต้นฉบับ')
    if s['tool']=='word' and ''.join(word_text(path).split())!=''.join(get_text(team,s).split()):
        raise PackageError('เอกสาร Word มีข้อความไม่ครบ')
    if s['tool']=='qr':return verify_qr(path,qr_text(team.brief))
    return dict(ok=True,proof='ตรวจไฟล์และเครื่องมือ '+evidence['version'])
