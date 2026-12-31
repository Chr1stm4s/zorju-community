"""Independently checked tasks. A recipe names a data format and a proof, never a required package."""
from __future__ import annotations
import csv,io,json,re
from html.parser import HTMLParser
from dataclasses import dataclass
import projects
from free_catalog import Unavailable,no_duplicates

@dataclass(frozen=True)
class Recipe:
    title:str
    terms:tuple
    suffix:tuple
    result:str
    arguments:tuple
    sample:str

SOURCE=('py','js','ts','lua','sql','cs','c','cpp','h','go','rs','java','html','css','rb','php')
def copy_type(brief):
    names=re.findall(r'\.('+'|'.join(SOURCE)+r')(?![a-z0-9_.-])',brief,re.I)
    if len(names)!=1:raise Unavailable('ขอชื่อไฟล์โค้ดหนึ่งไฟล์ในแฟ้มโครงการ')
    return names[0].lower()
def count_result(data,raw):
    rows=json.loads(raw,object_pairs_hook=no_duplicates)
    if not isinstance(rows,list) or len(rows)!=1:raise ValueError()
    values=[rows[0].get(k) for k in ('Lines','Code','Comment','Blank')]
    if not all(type(n)==int and n>=0 for n in values):raise ValueError()
    total,code,comments,blank=values
    if (total!=len(data.splitlines()) or rows[0]['Count']!=1 or total!=code+comments+blank or
            rows[0]['Bytes']!=len(data.encode()) or blank!=sum(not s.strip() for s in data.splitlines())):
        raise ValueError()
    return f'ทั้งหมด {total} บรรทัด\nโค้ด {code} บรรทัด\nความคิดเห็น {comments} บรรทัด\nบรรทัดว่าง {blank} บรรทัด'
def run(kind,tool,invoke,data,verified=None):
    args=verified or probe(kind,tool,invoke)
    raw=invoke(args,data.encode())
    if kind=='code-lines':
        try:return args,count_result(data,raw)
        except (ValueError,KeyError,TypeError,AttributeError,RecursionError) as e:
            raise Unavailable('ผลนับไม่ตรงกับขนาดไฟล์หรือจำนวนบรรทัดจริง') from e
    return args,verify(kind,data,raw)

RECIPES={
    'code-lines':Recipe('นับบรรทัดโค้ด',('counter','code','lines'),tuple('.'+s for s in SOURCE),'lines.txt',(),
                         '# demo\nx=1\n\nprint(x)\n'),
    'yaml-json':Recipe('แปลง YAML เป็น JSON',('yaml','processor'),('.yaml','.yml'),'data.json',
                 (('-o=json','-'),('-o','json','-'),('to','json')), 'label: ตัวอย่าง\nitems:\n  - 17\n  - 20\nok: true\n'),
    'json-yaml':Recipe('แปลง JSON เป็น YAML',('yaml','processor'),('.json',),'data.yaml',
                 (('-p=json','-o=yaml','-'),('-o=yaml','-'),('to','yaml')), '{"label":"ทดสอบ","items":[12,35],"valid":true}'),
    'csv-count':Recipe('นับแถวข้อมูล CSV',('csv','toolkit'),('.csv',),'count.txt',
                 (('count',),('count','-'),('--csv','count')), 'item,units\n"หนึ่ง,สอง",2\n"หลาย\nบรรทัด",5\n'),
    'csv-headers':Recipe('อ่านหัวตาราง CSV',('csv','toolkit'),('.csv',),'columns.txt',
                 (('headers','-j'),('headers','-j','-'),('headers','--just-names')), 'สินค้า,units,date\n"หนึ่ง,สอง",2,2026\n'),
    'html-title':Recipe('ดึงชื่อหน้าออกจาก HTML',('html','extract','selectors'),('.html','.htm'),'title.txt',
                 (('--text','title'),('title','text'),('-t','title')), '<html><head><title>ทดสอบ &amp; Test</title></head><body>no</body></html>'),
}
DATA=r'\s*(?:จากข้อความ(?:ว่า)?|จากข้อมูล(?:ว่า)?|ตัวอย่างเช่น|ข้อมูลตัวอย่าง|ทดลองกับ|ลองกับ|เนื้อหาว่า|ข้อความว่า)\s*'
def detect(goal):
    heading=re.split(DATA,goal,maxsplit=1)[0]
    if re.search('เขียนโปรแกรม|สร้างเครื่องมือ|เขียนเครื่องมือ|สร้างโปรแกรม|ใช้เครื่องมือ|จากเว็บไซต์|https?://',heading):return
    if re.search('นับบรรทัดโค้ด|นับจำนวนบรรทัดโค้ด|โค้ดกี่บรรทัด|นับบรรทัดของโค้ด|สถิติโค้ด|นับบรรทัดโปรแกรม',heading) and 'ไฟล์' in heading:
        return 'code-lines'
    if re.search('แปลง|เปลี่ยน|ส่งออก|ทำไฟล์|ทำเป็น|บันทึกเป็น|ขอไฟล์',heading):
        normalized=re.sub(r'เจ(?:ส|ซ)ั?น|เจสัน','json',heading.lower())
        normalized=re.sub('ยามล|แยมล|แยมเมล|ยามเมล|ยามล์|ยามแอล|yml','yaml',normalized)
        if 'yaml' in normalized and 'json' in normalized:
            if re.search(r'(?:เป็น|ให้ได้|ไปที่)\s*(?:ไฟล์)?\s*json',normalized):return 'yaml-json'
            if re.search(r'(?:เป็น|ให้ได้|ไปที่)\s*(?:ไฟล์)?\s*yaml',normalized):return 'json-yaml'
            return 'yaml-json' if normalized.index('yaml')<normalized.index('json') else 'json-yaml'
    if re.search(r'csv|ซีเอสวี',heading,re.I):
        if re.search(r'(?:เลือก|เอาเฉพาะ|ดึง|ตัดเอา).{0,30}คอลัมน์\s*(?:ที่)?\s*(?:[0-9]|แรก|หนึ่ง|สอง|สาม|สี่|ห้า)',heading):return
        if re.search('รวมหัวตาราง|รวมหัวคอลัมน์|เฉพาะแถว|ตามเงื่อนไข|แยกตาม|จัดกลุ่ม',heading) and 'ไม่รวม' not in heading:return
        if re.search('นับ.*(?:แถว|รายการ|ระเบียน|บรรทัด)|กี่แถว|กี่รายการ|จำนวนแถว',heading):return 'csv-count'
        if re.search('ดู|อ่าน|ดึง|บอก|ขอ|แสดง|แยก',heading) and re.search('หัวตาราง|หัวคอลัมน์|ชื่อคอลัมน์|หัวข้อคอลัมน์',heading):return 'csv-headers'
    if re.search('html|เอชทีเอ็มแอล',heading,re.I) and re.search(r'(?:ดึง|อ่าน|แยก|ขอ).{0,30}(?:ชื่อหน้า|ชื่อเรื่อง|title)',heading,re.I):
        return 'html-title'

def input_text(o,brief,kind):
    rule=RECIPES[kind]
    parts=re.split(DATA,brief,maxsplit=1)
    if len(parts)>1:
        data=parts[1]
    else:
        paths=[p for base,p in projects.sources(o.profile().get('roots',''),rule.suffix) if
            p.suffix.lower() in rule.suffix and re.search(r'(?<![A-Za-z0-9_.-])'+re.escape(p.name)+r'(?![A-Za-z0-9_.-])',brief,re.I)]
        if len(paths)!=1:raise Unavailable('ขอชื่อไฟล์เดียวในแฟ้มโครงการ หรือพูดต่อว่า จากข้อความ แล้วตามด้วยข้อมูล')
        path=paths[0]
        if path.stat().st_size>512000:raise Unavailable('ขอแบ่งข้อมูลเป็นไฟล์ย่อยไม่เกิน 512,000 ไบต์')
        try:data=path.read_text(encoding='utf-8-sig')
        except (UnicodeError,OSError) as e:raise Unavailable('ยังอ่านไฟล์ UTF-8 นี้ไม่ได้') from e
    if not data.strip() or len(data.encode())>512000:raise Unavailable('ต้องมีข้อมูลและมีขนาดไม่เกิน 512,000 ไบต์')
    return data

class Title(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title=[]
        self.inside=False
    def handle_starttag(self,tag,attrs):
        if tag=='title':self.inside=True
    def handle_endtag(self,tag):
        if tag=='title':self.inside=False
    def handle_data(self,value):
        if self.inside:self.title.append(value)

def yaml_data(text):
    import yaml
    class Local(yaml.SafeLoader):
        depth=nodes=0
        def compose_node(self,parent,index):
            self.nodes+=1
            self.depth+=1
            event=self.peek_event()
            if self.nodes>40000 or self.depth>60 or getattr(event,'anchor',None) or getattr(event,'tag',None):raise ValueError()
            try:return super().compose_node(parent,index)
            finally:self.depth-=1
        def construct_mapping(self,node,deep=False):
            items=self.construct_pairs(node,deep=deep)
            result=no_duplicates(items)
            if not all(isinstance(k,str) for k in result):raise ValueError()
            return result
    try:return yaml.load(text,Loader=Local)
    except yaml.YAMLError as exc:raise ValueError() from exc

def reference(kind,data):
    if kind=='code-lines':return len(data.splitlines())
    if kind=='yaml-json':return yaml_data(data)
    if kind=='json-yaml':return json.loads(data,object_pairs_hook=no_duplicates)
    if kind.startswith('csv-'):
        rows=csv.reader(io.StringIO(data,newline=''),strict=True)
        headers=next(rows)
        if not headers or not all(v.strip() for v in headers):raise ValueError()
        count=0
        for line in rows:
            if not line:continue
            if len(line)!=len(headers):raise ValueError()
            count+=1
        return str(count) if kind=='csv-count' else '\n'.join(headers)
    if kind=='html-title':
        doc=Title();doc.feed(data);doc.close()
        value=''.join(doc.title).strip()
        if value:return value
    raise ValueError()
def canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False)
def expected(kind,data):
    try:return canonical(reference(kind,data))
    except (ValueError,TypeError,csv.Error,StopIteration,RecursionError,OverflowError) as e:
        raise Unavailable('อ่านต้นฉบับไม่ครบหรือข้อมูลกำกวม ขอไฟล์มาตรฐานที่ไม่มีชื่อคอลัมน์หรือคีย์ซ้ำ') from e

def verify(kind,data,output):
    wanted=expected(kind,data)
    try:
        text=output.decode('utf-8-sig')
        if kind=='yaml-json':actual=json.loads(text,object_pairs_hook=no_duplicates)
        elif kind=='json-yaml':actual=yaml_data(text)
        else:actual=text.replace('\r\n','\n').strip()
        if not text.strip() or wanted!=canonical(actual):raise ValueError()
        return text
    except (ValueError,TypeError,RecursionError,OverflowError) as exc:
        raise Unavailable('ทวนผลแล้วเนื้อหาไม่ตรงกับต้นฉบับ') from exc

def probe(kind,tool,invoke):
    rule=RECIPES[kind]
    if kind=='code-lines':
        args=('--format','json','--no-config')
        try:
            summary=count_result(rule.sample,invoke(args,rule.sample.encode(),copy_as='py'))
            if 'โค้ด 2 บรรทัด' in summary and 'ความคิดเห็น 1 บรรทัด' in summary:return args
        except (ValueError,KeyError,TypeError,AttributeError,RecursionError):pass
        raise Unavailable('ผลนับบรรทัดในตัวอย่างไม่ตรง')
    for args in rule.arguments:
        try:
            verify(kind,rule.sample,invoke(args,rule.sample.encode()))
        except Unavailable:continue
        return args
    raise Unavailable('ลองใช้ '+tool+' กับตัวอย่างแล้วไม่ผ่าน ยังไม่ได้ส่งข้อมูลจริงให้โปรแกรม')
