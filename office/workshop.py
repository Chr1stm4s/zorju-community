"""Local data tools. Run generated SELECTs only over an isolated copy of selected tables."""
import csv, io, json, re, sqlite3
from html.parser import HTMLParser
import work,projects
from decimal import Decimal,InvalidOperation
import collections,hashlib

def pattern(tool,source,repaired):
    return ('เทียบต้นฉบับก่อนเขียน · ' if source else '')+{
        'pivot':'คำนวณจากทุกแถวและตรวจซ้ำด้วยการเรียงกลุ่ม',
        'dashboard':'ตรวจตารางก่อนสร้างหน้าเว็บออฟไลน์',
        'web':'จำกัดทรัพยากรในหน้าแล้วตรวจโครงสร้าง HTML',
        'recheck':'ตรวจต้นฉบับเดิมแล้วแยกผลใหม่',
        'utility':'อ่านคู่มือจากโปรแกรม ทดสอบด้วยตัวอย่างอิสระและทวนผลจากข้อมูลที่รับจริง',
        'convert':'ตรวจไฟล์โปรแกรมในพื้นที่แยก ลองข้อมูลจำลองแล้วทวนกับต้นฉบับ',
        'desktop':'ตรวจหน้าต่างที่เปิดเองและตรวจผลหลังกดทุกขั้น',
        'install':'ตรวจสิทธิ์ โปรแกรม และการเปิดใช้งานหลังติดตั้ง',
        'qr':'สร้างคิวอาร์ในเครื่องและตรวจไฟล์ภาพ',
        'word':'ตรวจข้อความในเอกสาร Word หลังเขียน',
        'sheet':'เปิด Excel ทวนค่าทุกช่องกับต้นฉบับ คงรหัสและเก็บที่มา',
        'json':'เปรียบเทียบข้อมูลก่อนและหลังจัดรูปแบบ',
        'find_text':'อ้างอิงแฟ้มและตำแหน่งที่พบข้อความ',
        'browse':'บันทึกหน้าเว็บและตรวจที่มา แยกการอ่านออกจากการส่ง',
        'implement':'เขียนโปรแกรมในเครื่อง ตรวจโครงสร้างก่อนส่ง',
        'tests':'ตั้งตัวอย่างแยกจากคนเขียนโปรแกรม',
        'program':'ลองตัวอย่าง สลับลำดับ ติดตั้งและตรวจรุ่นจากคลัง',
        'run_tool':'ทวนรุ่นที่ใช้และตรวจผลซ้ำกับไฟล์ที่ส่ง',
        'table':'ทดลองคำสั่งคำนวณแบบอ่านอย่างเดียว ตรวจผลซ้ำด้วยลำดับแถวกลับด้าน',
        'text':'ตรวจร่างกับข้อกำหนดทีละข้อก่อนส่ง',
        'outline':'แยกข้อมูลยืนยันได้ออกจากข้อเสนอแล้วส่งต่อ',
        'research':'จับคู่ชื่อไฟล์และเนื้อหาพร้อมบรรทัดอ้างอิง',
        'movie':'ยืนยันช็อต ภาพตัวอย่าง ความยาวและแทร็กจากไฟล์ส่งออก',
        'image':'ถอดรหัสภาพและเทียบกับโจทย์'}[tool]+(' · ทวนข้อบกพร่องรอบก่อน' if repaired else '')

def wrap(s):
    policy="""<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">"""
    return re.sub(r'<head\s*>',lambda m:m[0]+policy,s,count=1,flags=re.I)
class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags=set()
        self.ok=True
    def handle_starttag(self,t,attrs):
        self.tags.add(t)
        if t in ('script','iframe','object','embed','form','base','link','frame','svg','math'):self.ok=False
        for key,value in attrs:
            if key.startswith('on') or key in ('srcdoc','action','srcset','ping'):self.ok=False
            if key in ('href','src') and not (value or '').startswith(('#','data:image/png;base64,','data:image/jpeg;base64,')):self.ok=False
            if key=='http-equiv' and (value or '').lower()!='content-security-policy':self.ok=False
def static(text):
    p=Page()
    p.feed(text)
    return (p.ok and {'html','head','body'}<=p.tags and 'Content-Security-Policy' in text and
            '</html>' in text.lower() and not re.search(r'javascript:|@import|url\(',text,re.I))

def datasets(roots,brief):
    files=[]
    for base,p in projects.sources(roots):
        if p.suffix.lower() not in ('.csv','.tsv') or p.stat().st_size>1000000:continue
        try:raw=p.read_text(encoding='utf-8-sig')
        except (UnicodeError,OSError):continue
        if re.search(r'password|-----BEGIN |secret|token|รหัสผ่าน|api.key',raw,re.I):continue
        score=len(projects.tokens(brief)&projects.tokens(p.stem+' '+base.name+' '+raw[:500]))
        if not score:continue
        data=list(csv.reader(io.StringIO(raw),delimiter=',' if p.suffix.lower()=='.csv' else '\t'))
        if len(data)<2 or len(data)>15000 or len(data[0])>32:continue
        head=data[0]
        if not head or len(set(head))!=len(head) or any(len(row)!=len(head) for row in data):continue
        files.append((score,p.name,data))
    return sorted(files,key=lambda x:-x[0])[:4]

def calc(inputs,program,rev=False):
    if len(program)>2400 or not re.match(r'^\s*SELECT\b',program,re.I):raise ValueError('ต้องใช้ SELECT เท่านั้น')
    db=sqlite3.connect(':memory:')
    used=set()
    try:
        db.execute('PRAGMA temp_store=MEMORY')
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,1500000)
        for i,(_,name,data) in enumerate(inputs,1):
            head=data[0]
            cols=','.join('"'+x.replace('"','""')+'" NUMERIC' for x in head)
            db.execute(f'CREATE TABLE t{i} ({cols})')
            db.executemany('INSERT INTO t%d VALUES (%s)'%(i,','.join('?' for _ in head)),reversed(data[1:]) if rev else data[1:])
        def auth(op,a,b,db,src):
            if op==sqlite3.SQLITE_SELECT:return sqlite3.SQLITE_OK
            if op==sqlite3.SQLITE_READ and a in {'t'+str(i+1) for i in range(len(inputs))}:
                used.add(a)
                return sqlite3.SQLITE_OK
            if op==sqlite3.SQLITE_FUNCTION and b in ('sum','count','max','min','avg','total','round','coalesce','ifnull','nullif','abs','substr','trim','like','upper','lower','length','replace','group_concat','date','strftime'):return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY
        db.set_authorizer(auth)
        budget=iter(range(5000))
        db.set_progress_handler(lambda:next(budget,None) is None,1000)
        db.execute('SELECT 1')
        cur=db.execute(program)
        rows=[]
        size=0
        for r in cur:
            size+=len(str(r))
            if size>1200000 or len(rows)>=15000 or any(isinstance(v,bytes) for v in r):raise ValueError('ผลลัพธ์ใหญ่เกินไป')
            rows.append(r)
        if not rows or not used or all(all(x is None for x in r) for r in rows):raise ValueError('ยังไม่ได้ผลจากต้นฉบับ')
        return [c[0] for c in cur.description],rows
    finally:db.close()

def sales(inputs,brief):
    if len(inputs)!=1 or not re.search('แยก|รายสินค้า|แต่ละ',brief) or not re.search('ยอดขาย|รายได้',brief):return None
    if re.search('เฉพาะ|ส่วนลด|ภาษี|เดือน|รายวัน|คืนสินค้า|รายสาขา|แยกตามวัน|แยกตามสาขา',brief):return None
    h=inputs[0][2][0]
    columns=[]
    for options in [('สินค้า','ชื่อสินค้า','product'),('จำนวน','จำนวนขาย','quantity','qty'),('ราคา','ราคาต่อหน่วย','price')]:
        col=next((i for i,c in enumerate(h) if c.lower() in options),None)
        if col is None:return None
        columns.append(col)
    return columns

def compile_sales(inputs,indexes):
    h=inputs[0][2][0]
    label,qty,price=['"'+h[i].replace('"','""')+'"' for i in indexes]
    return f'SELECT {label}, SUM({qty} * {price}) AS "ยอดขายรวม" FROM t1 GROUP BY {label} ORDER BY "ยอดขายรวม" DESC, {label}'

def audit(inputs,brief,program):
    head,rows=calc(inputs,program)
    _,again=calc(inputs,program,True)
    if sorted(map(str,rows))!=sorted(map(str,again)):raise ValueError('ผลเปลี่ยนตามลำดับข้อมูล ต้องคำนวณทีละแถวก่อนรวม')
    indexes=sales(inputs,brief)
    if indexes:
        name,qty,price=indexes
        def verify(data,got):
            expected=collections.defaultdict(Decimal)
            for row in data[1:]:
                expected[row[name]]+=Decimal(row[qty])*Decimal(row[price])
            for label,total in expected.items():
                if not any(label in r and any(isinstance(v,(float,int)) and abs(Decimal(str(v))-total)<Decimal('.0001') for v in r) for r in got):
                    raise ValueError('ยอดรายสินค้าไม่ตรง ต้องคูณจำนวนกับราคาในแต่ละแถวก่อนบวก SUM(จำนวน * ราคา)')
        verify(inputs[0][2],rows)
        demo=[inputs[0][2][0]]
        for label,count,cost in [('A',3,17),('B',1,21),('A',2,31)]:
            row=['']*len(demo[0])
            row[name],row[qty],row[price]=label,str(count),str(cost)
            demo.append(row)
        verify(demo,calc([(1,'sample',demo)],program)[1])
    return head,rows

def table(roots,brief,folder,ask,prompt,library):
    inputs=datasets(roots,brief)
    if not inputs:raise work.Blocked('ไม่พบไฟล์ CSV หรือ TSV ที่ตรงกับงานนี้')
    meta={'t'+str(i+1):[name,data[0],data[1:4],len(data)-1] for i,(_,name,data) in enumerate(inputs)}
    spec='เขียนโปรแกรม SQLite SELECT หนึ่งคำสั่งคำนวณจากตารางจริง ระบุชื่อคอลัมน์ด้วย double quotes ใช้ชื่อ t1, t2 ตามข้อมูล ห้ามสมมติผลลัพธ์ ตอบ JSON {"sql":"SELECT ..."}'
    # Skills contain only a validated formula, not rows, literals or filenames.
    skill=None
    if sales(inputs,brief):
        skill='sales/'+hashlib.sha256(json.dumps(inputs[0][2][0]).encode()).hexdigest()
    program=library.get(skill,'') if skill else ''
    reused=False
    for attempt in range(3):
        reused=bool(program)
        if attempt==2 and skill:
            program=compile_sales(inputs,sales(inputs,brief))
        if not program:
            try:program=ask(spec,json.dumps(meta,ensure_ascii=False)+'\n'+brief+'\n'+prompt[:1550]).get('sql','')
            except work.Blocked as exc:
                if not skill or 'คำตอบยาวเกิน' not in str(exc):raise
                program=compile_sales(inputs,sales(inputs,brief))
        if isinstance(program,str):program=program.strip().removesuffix(';')
        try:
            head,rows=audit(inputs,brief,program)
            break
        except (sqlite3.Error,ValueError,TypeError,InvalidOperation) as e:
            if attempt==2:raise work.Blocked('ตรวจสูตรไม่ผ่าน '+str(e)[:140]) from e
            spec+='\nแก้สูตรนี้ '+str(program)[:650]+' เพราะ '+str(e)[:160]
            program=''
    if skill and not re.search(r"'|;|--|/\*|\d",re.sub(r'\bt1\b','',program,flags=re.I)) and len(program)<450:
        library[skill]=program
    buf=io.StringIO()
    writer=csv.writer(buf)
    for row in [head]+rows:
        writer.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v for v in row])
    out=work.atomic(folder/'result.csv','\ufeff'+buf.getvalue())
    if len(list(csv.reader(io.StringIO(out.read_text(encoding='utf-8-sig')))))!=len(rows)+1:raise work.Blocked('แถวในไฟล์ส่งออกไม่ครบ')
    work.atomic(folder/'verified.sql',program)
    return out,('ใช้สูตรของทีม · ' if reused else '')+'ตรวจผลคำนวณสองลำดับ ได้ '+str(len(rows))+' แถว'

def sales_check(roots,brief,path):
    """Independent arithmetic referee for a per-product revenue table, including repeated SKUs."""
    inputs=datasets(roots,brief)
    ix=sales(inputs,brief)
    if not ix:return None
    name,count,price=ix
    totals=collections.defaultdict(Decimal)
    entries=inputs[0][2][1:]
    for row in entries:totals[row[name]]+=Decimal(row[count])*Decimal(row[price])
    rows=list(csv.reader(io.StringIO(path.read_text(encoding='utf-8-sig'))))
    if len(rows)<2:raise ValueError('ไม่มีข้อมูลในไฟล์ผลลัพธ์')
    head=rows[0]
    def amount(s):
        try:return Decimal(s)
        except InvalidOperation:return None
    for label in range(len(head)):
        for col in range(len(head)):
            if col==label:continue
            if all(len([r for r in rows[1:] if len(r)==len(head) and r[label]==p and amount(r[col])==v])==1 for p,v in totals.items()):
                total=sum(totals.values())
                winner=' และ '.join(p for p,v in totals.items() if v==max(totals.values()))
                if len(rows)-1!=len(totals) and not (len(rows)==len(totals)+2 and amount(rows[-1][col])==total and 'รวม' in rows[-1][label]):
                    continue
                return dict(names={k:str(v) for k,v in totals.items()},total=str(total),winner=winner,number=len(entries))
    raise ValueError('ตัวเลขในไฟล์ส่งออกไม่ตรงกับการคูณรายแถว')

def summary_ok(facts,body):
    text=body.replace(',','').replace('*','')
    totals=re.findall(r'(?:ยอดรวมทั้งร้าน|ยอดขายรวมทั้งร้าน|รวมทั้งหมด|ยอดรวมสุทธิทั้งร้าน|ยอดขายทั้งหมด)[^\d\n]{0,26}(\d+(?:\.\d+)?)',text)
    return (not re.search('ไม่สอดคล้อง|ยอดไม่ตรง|ยอดคลาดเคลื่อน|ตัวเลขขัดกัน',text)
            and facts['winner'] in text and bool(re.search(r'(?<![\d.])'+re.escape(facts['total'])+r'(?:\.00)?(?![\d.])',text))
            and all(Decimal(v)==Decimal(facts['total']) for v in totals))

def sales_report(facts):
    lines=['# สรุปยอดขายแยกตามสินค้า','',
           f"ยอดรวมทั้งร้าน **{facts['total']} บาท** จากรายการขาย {facts['number']} รายการ",
           f"สินค้าที่ทำรายได้สูงสุดคือ **{facts['winner']}**",'']
    for name,amount in sorted(facts['names'].items(),key=lambda x:-Decimal(x[1])):
        lines.append(f'- {name} ได้ {amount} บาท')
    lines.extend(['','คำนวณจากจำนวนคูณราคาของแต่ละรายการ แล้วจึงรวมยอดตามสินค้า'])
    return '\n'.join(lines)
