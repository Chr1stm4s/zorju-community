"""Employees author, test, install and reuse small data programs inside this office."""
from __future__ import annotations
import hashlib
import json
import os
import re
import time
from pathlib import Path
import lab, languages, runtimes, winrepo
import projects
import quality
import work

AUTHOR="""Write one reusable local program for the owner's requirement. Choose its language yourself from the available runtimes. Consider the problem, not the language used for some previous program.
Return JSON only {"name":"ชื่อไทยสั้น ๆ","purpose":"อธิบายข้อมูลเข้าและผลในหนึ่งประโยค","language":"lowercase language name","source":"the complete program"}.
Select one language. Use the recommended choice if a good fit, otherwise choose a better fit. If required_language is present, respect it. The input is always a plain STRING. Return one plain STRING, even for numbers. No explanation or prefix in the output unless requested. Trim spaces unless otherwise requested. Default list delimiter is comma without spaces. Use active_guide for the chosen language. Standalone scripts must write only the result to stdout. Generalize to unseen inputs. No tests inside code, diagnostics, async, side effects, filesystem, environment, dates, random or network. Handle empty and boundary inputs. Do not use Markdown. If a previous run failed, fix its cause using the supplied evidence. You may switch language to solve an error unless explicitly required."""
TESTER="""Independently design concrete input and expected output pairs to check a program, without writing code. Test exactly the owner's requirement on small invented examples. Answer as JSON {"cases":[{"input":"...","expected":"..."}]}.
Provide four distinct small inputs, varied outputs, including a boundary case. Keep examples under 28 characters to avoid counting errors. For lists, test single items and a multi-item input. Both input and expected output are plain STRINGS even for numbers. No explanation or prefix. Trim spaces unless otherwise requested. Default list delimiter is comma with no spaces. Keep any fixed target in the task exactly the same across examples, including in negative tests. For example, when counting a specified word, do not count any other words. Use realistic valid inputs with manually verified results, avoiding unspecified special cases, invalid input and ambiguous rounding. Never copy personal data."""
CREATE=r'(?:สร้าง|เขียน|พัฒนา|ทำ|ออกแบบ|อัปเดต|ปรับปรุง|อัพเดต|แก้ไข)\s*(?:โค้ด|สคริปต์|เครื่องมือ|โปรแกรม|ฟังก์ชัน|ตัวช่วย)'
USE=r'(?:ใช้|ทดลอง|ลองใช้|เรียกใช้|รัน|ทดสอบ)\s*(?:เครื่องมือ|โปรแกรม|ตัวช่วย|สคริปต์)'
SAMPLE=r'\s*(?:ทดลอง(?:ใช้)?กับ|ลอง(?:ใช้)?กับ|ทดสอบกับ|แล้วใช้กับ|ลองข้อมูล|ข้อมูลตัวอย่าง|ตัวอย่างเช่น)\s*'
def dump(data):return json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def hashbytes(b):return hashlib.sha256(b).hexdigest()
def ident(label):return re.sub(r'[\s._-]','',str(label)).casefold()
def label(name):
    if isinstance(name,str):
        return re.sub(r'[^\wก-๙ -]','',name).strip()[:42]
    return ''
def split(brief):
    parts=re.split(SAMPLE,brief,maxsplit=1)
    return parts[0].strip(),parts[1].strip() if len(parts)>1 else None
def given(brief):
    m=re.search(r'(?:เครื่องมือ|โปรแกรม|ตัวช่วย|สคริปต์|ฟังก์ชัน)\s*(?:ใหม่)?\s*(?:ชื่อว่า|ชื่อ)\s*["“]?(.{1,42}?)(?:["”]|\s*(?:สำหรับ|เพื่อ|ที่ใช้|เอาไว้|ไว้ใช้|ไว้|ใช้ทำ|โดย|ให้)|\s+|$)',brief)
    return label(m[1]) if m else ''
def classify(brief):
    if re.search(CREATE,brief):return 'program'
    if re.search(USE,brief):return 'run_tool'

def authored(goal,ask,repair=None,avoid=(),*,team=None,who=''):
    choices,needed,excluded,flexible=runtimes.options(goal,avoid,team)
    if not choices and not flexible:raise lab.Invalid('ยังไม่มีภาษาใหม่ให้ทดลอง')
    recommended=choices[0] if choices else ''
    message={'requirement':goal,'recommended':recommended}
    if needed:message['required_language']=needed
    message['runtimes']={k:runtimes.guide(k) for k in choices}
    external=any(k not in languages.NAMES for k in choices)
    if flexible or external:message['additional_interpreters']=runtimes.PROPOSE+' You may also choose csharp or vbnet compiled with Roslyn. '+runtimes.clr.EXTRA+' '+runtimes.tc.EXTRA
    if needed and needed not in languages.NAMES and needed not in runtimes.HINTS and re.search('คอมไพล์|คอมไพเลอร์|compiler',goal,re.I):
        message['active_compiler_requirement']='Return runtime with compiler, packages, extension and args. '+runtimes.tc.EXTRA
    if avoid or excluded:message['excluded_languages']=sorted(set(avoid)|excluded)
    rule=quality.guidance(quality.contract(goal))
    if rule:message['precision']=rule
    if quality.item_separator(goal):message['input_format']=quality.item_hint(goal)
    if repair:message.update(repair)
    message['active_guide']=runtimes.guide(recommended) if recommended else runtimes.DEFAULT
    result=ask(AUTHOR,dump(message),2300)
    src=result.get('source')
    if not isinstance(src,str):raise lab.Invalid('ไม่พบโปรแกรม')
    src=re.sub(r'^'+'\x60{3}'+r'(?:[a-zA-Z0-9_#+.-]+[ \t]*\r?\n)?\s*|\s*'+'\x60{3}'+r'$','',src.strip())
    lang=runtimes.canonical(result.get('language')) or needed or languages.from_source(src)
    if len(src)>lab.MAX_CODE:raise lab.Invalid('โปรแกรมยาวเกินกำหนด')
    if not src or '\0' in src:raise lab.Invalid('ไม่พบเนื้อหาของโปรแกรม')
    more=flexible and runtimes.valid(lang) and lang not in languages.NAMES and lang not in avoid and lang not in excluded
    if lang not in choices and not more:raise lab.Invalid('เลือกภาษาที่ใช้ได้จาก '+', '.join(runtimes.title(k) for k in choices))
    if message.get('active_compiler_requirement') and not (isinstance(result.get('runtime'),dict) and result['runtime'].get('compiler')):
        raise lab.Invalid('Specify a compiled language runtime as requested')
    title=given(goal) or label(result.get('name')) or 'จัดข้อมูล'
    result_code=dict(name=title,language=lang,purpose=' '.join(str(result.get('purpose','')).split())[:170],source=src)
    if (result.get('libraries') or result.get('link')) and lang in languages.NAMES:raise lab.Invalid('External libraries require a compiler')
    if lang in languages.NAMES:
        try:languages.check_structure(src,lang)
        except (ValueError,SyntaxError,RecursionError,UnicodeError) as e:raise lab.Invalid(str(e)[:210]) from e
    else:
        try:
            libs=result.get('libraries')
            if lang in runtimes.clr.COMPILERS and not libs and not re.search(runtimes.clr.LIBRARY,goal,re.I):
                libs=runtimes.clr.namespaces(src)
            result_code['runtime']=runtimes.bind(team,who,lang,result.get('runtime',{}),goal,libraries=libs,link=result.get('link'))
        except winrepo.WindowsError as e:
            if needed:raise
            raise lab.Invalid(runtimes.title(lang)+' · '+str(e)+' ลองใช้ภาษาอื่นที่พร้อมแล้ว') from e
    return result_code

def specimens(goal,ask):
    resp=ask(TESTER,dump({'requirement':goal,'input_format':quality.item_hint(goal)}),1300)
    items=resp.get('cases')
    if not isinstance(items,list):raise lab.Invalid('ไม่มีกรณีทดสอบ')
    tests={}
    for row in items[:7]:
        if not isinstance(row,dict) or 'input' not in row or 'expected' not in row:continue
        v=row['input']
        y=row['expected']
        if type(v) in (str,int,float) and type(y) in (str,int,float) and len(str(v))+len(str(y))<=2500:
            v=str(v);y=str(y)
            if v in tests and tests[v]!=y:raise lab.Invalid('ตัวอย่างเดียวกันมีสองคำตอบ')
            tests[v]=y
    if len(tests)<3 or len(set(tests.values()))<2:raise lab.Invalid('ต้องมีตัวอย่างที่ต่างกันอย่างน้อยสามชุด')
    return [dict(input=v,expected=y) for v,y in tests.items()]

def check(code,cases,language='javascript',*,payload=None,office=None,guard=None):
    inputs=[t['input'] for t in cases]
    want=[t['expected'] for t in cases]
    result=runtimes.execute(payload or dict(source=code,language=language),inputs+inputs[::-1],office,guard)
    if result[:len(inputs)]!=result[len(inputs):][::-1]:raise lab.Invalid('ผลการทดสอบซ้ำไม่ตรงกัน')
    failed=[dict(input=inputs[i][:180],expected=target[:180],actual=str(actual)[:180])
            for i,(target,actual) in enumerate(zip(want,result)) if actual!=target]
    if failed:raise lab.Invalid(dump(failed[:4])[:1100])
    return len(inputs)

class Shelf:
    """Immutable versions. The active version only changes after disk readback and verification."""
    def __init__(self,office):
        self.o=office
        self.root=office.root/'Tools'
        office.sql("""CREATE TABLE IF NOT EXISTS programs(
             alias TEXT, version INTEGER, name TEXT, purpose TEXT, source_hash TEXT, author TEXT,
             job INTEGER, rev INTEGER, step INTEGER, created INTEGER, uses INTEGER DEFAULT 0,
             active INTEGER DEFAULT 0, PRIMARY KEY(alias,version), UNIQUE(job,rev,step))""")
        if 'language' not in {r['name'] for r in office.sql('PRAGMA table_info(programs)')}:
            office.sql("ALTER TABLE programs ADD COLUMN language TEXT NOT NULL DEFAULT 'javascript'")
        office.sql("CREATE UNIQUE INDEX IF NOT EXISTS one_live ON programs(alias) WHERE active=1")
        office.sql("""CREATE TABLE IF NOT EXISTS tool_usage(
             job INTEGER,rev INTEGER,step INTEGER,alias TEXT,version INTEGER,
             input_path TEXT,input_hash TEXT,output_hash TEXT,stamp INTEGER,
             PRIMARY KEY(job,rev,step))""")
        office.sql("CREATE INDEX IF NOT EXISTS tool_history ON tool_usage(alias,version)")

    def catalog(self):
        return self.o.sql("SELECT name,purpose,version,author,uses,language FROM programs WHERE active=1 ORDER BY created DESC")

    def active(self,name):
        rows=self.o.sql("SELECT * FROM programs WHERE alias=? AND active=1",ident(name))
        if not rows:raise work.Blocked('ยังไม่มีเครื่องมือนี้ ลองพูดว่า ขอดูเครื่องมือ')
        return rows[0]

    def match(self,brief):
        key=ident(brief)
        return next((x['name'] for x in sorted(self.catalog(),key=lambda x:-len(ident(x['name'])))
                     if ident(x['name']) in key),None)

    def folder(self,row):
        folder=self.root/hashbytes(row['alias'].encode())[:24]/('v'+str(row['version']))
        for part in [self.root,folder.parent,folder]:
            if part.is_symlink() or (part.exists() and not projects.safe(part)):
                raise work.Blocked('ตำแหน่งเครื่องมือเปลี่ยน ขอพักการติดตั้งไว้ก่อน')
        if not folder.resolve().is_relative_to(self.o.root):raise work.Blocked('แฟ้มเครื่องมืออยู่นอกออฟฟิศ')
        return folder

    def read(self,row):
        path=self.folder(row)/'manifest.json'
        try:
            if not projects.safe(path) or path.stat().st_size>300000:raise ValueError()
            raw=path.read_bytes()
            if hashbytes(raw)!=row['source_hash']:raise ValueError()
            data=json.loads(raw)
            lang=data.get('language','javascript')
            if lang!=row['language']:raise ValueError()
            source=path.parent/('source.'+runtimes.extension(data)+'.txt')
            if not projects.safe(source) or source.stat().st_size>120000 or source.read_bytes()!=data['source'].encode('utf8'):
                raise ValueError()
            return data
        except (OSError,ValueError,KeyError,TypeError) as e:
            raise work.Blocked('เครื่องมือถูกแก้ไขหลังตรวจ ขอหยุดใช้และเลือกรุ่นก่อน') from e

    def install(self,code,cases,author,j,n,guard,allow_update=False):
        lang=code.get('language','javascript')
        if lang not in languages.NAMES:
            try:runtimes.resolve(code,self.o,guard)
            except (KeyError,ValueError,TypeError) as exc:raise work.Blocked('หลักฐานตัวรันไม่ตรงกับภาษาที่เลือก') from exc
        data=dict(code,cases=cases,author=author,format=1)
        raw=dump(data).encode()
        checksum=hashbytes(raw)
        alias=ident(code['name'])
        if not alias:raise work.Blocked('ขอชื่อเครื่องมืออีกชื่อหนึ่ง')
        with self.o.lock:
            guard()
            existing=self.o.sql("SELECT * FROM programs WHERE job=? AND rev=? AND step=?",j['id'],j['rev'],n)
            if existing:
                self.read(existing[0])
                if existing[0]['source_hash']!=checksum or not existing[0]['active']:
                    raise work.Blocked('มีการเปลี่ยนรุ่นแล้ว ขอให้ระบุงานใหม่เพื่อปรับอีกครั้ง')
                return existing[0]
            latest=self.o.sql("SELECT * FROM programs WHERE alias=? ORDER BY version DESC LIMIT 1",alias)
            if latest and not allow_update:
                if latest[0]['active'] and latest[0]['source_hash']==checksum:
                    self.read(latest[0])
                    return latest[0]
                raise work.Blocked('มีเครื่องมือชื่อนี้แล้ว บอกว่าอัปเดตเครื่องมือชื่อ '+code['name']+' ถ้าต้องการรุ่นใหม่')
            version=latest[0]['version']+1 if latest else 1
            row=dict(alias=alias,version=version,language=lang,name=code['name'],purpose=code['purpose'],source_hash=checksum,
                     author=author,job=j['id'],rev=j['rev'],step=n,created=time.time_ns())
            folder=self.folder(row)
            while folder.exists():
                row['version']+=1
                folder=self.folder(row)
            folder.mkdir(parents=True)
            work.atomic(folder/('source.'+runtimes.extension(data)+'.txt'),code['source'])
            work.atomic(folder/'manifest.json',raw)
            self.read(row)
            guard()
            self.o.db.execute("BEGIN IMMEDIATE")
            try:
                self.o.sql('UPDATE programs SET active=0 WHERE alias=?',alias)
                self.o.db.execute("""INSERT INTO programs(alias,version,name,purpose,source_hash,author,job,rev,step,created,language,active)
                   VALUES (:alias,:version,:name,:purpose,:source_hash,:author,:job,:rev,:step,:created,:language,1)""",row)
                self.o.db.commit()
            except BaseException:
                self.o.db.rollback()
                raise
            if data.get('runtime'):runtimes.remember(self.o,data['runtime'])
            return row

    def use(self,name,value,guard,context=None):
        row=self.active(name)
        data=self.read(row)
        try:
            output=runtimes.execute(data,[value,value],self.o,guard)
            if output[0]!=output[1] or not isinstance(output[0],str):raise lab.Invalid()
            quality.validate(data.get('contract'),value,output[0])
        except lab.Invalid as e:raise work.Blocked('เครื่องมือไม่ผ่านกับข้อมูลชุดนี้ ลองปรับโปรแกรมหรือแบ่งข้อมูล') from e
        with self.o.lock:
            guard()
            if self.active(name)['version']!=row['version']:raise work.Blocked('เปลี่ยนรุ่นระหว่างทำงาน กรุณาบอกให้ทำต่อ')
            if context:
                j,n,folder=context
                saved=work.atomic(folder/'original.txt',value)
                work.atomic(folder/'receipt.json',dump(dict(name=name,version=row['version'],language=row['language'],source=row['source_hash'],
                    input=hashbytes(value.encode()),digest=hashbytes(output[0].encode()),length=len(output[0]))))
                self.o.sql("INSERT OR REPLACE INTO tool_usage VALUES(?,?,?,?,?,?,?,?,?)",j['id'],j['rev'],n,
                           row['alias'],row['version'],str(saved.relative_to(self.o.output)),
                           hashbytes(value.encode()),hashbytes(output[0].encode()),time.time_ns())
            self.o.sql("UPDATE programs SET uses=uses+1 WHERE alias=? AND version=?",row['alias'],row['version'])
        return output[0]

    def history(self,name,version=None):
        selector=' AND u.version=?' if version else ''
        return self.o.sql("""SELECT u.*,j.staff,j.origin,j.kind FROM tool_usage u JOIN jobs j ON j.id=u.job
            WHERE u.alias=? AND EXISTS (SELECT 1 FROM lines WHERE who='owner' AND scope='team' AND turn=j.origin)"""
            +selector+" ORDER BY u.stamp DESC",ident(name),*([version] if version else []))

    def used_in(self,name):
        history=self.history(name)
        lines=[]
        for x in history[:100]:
            key='team/%d/%d'%(x['job'],x['rev'])
            team=self.o.get(key,{})
            deps={x['step']}
            for i,s in enumerate(team.get('steps',[]),1):
                if set(s['needs'])&deps:deps.add(i)
            lines.append(f"งาน {x['job']} ฉบับ {x['rev']} · เครื่องมือรุ่น {x['version']} · ขั้นที่ "+', '.join(map(str,sorted(deps))))
        self.o.emit('preview',kind='text',title='งานที่ใช้ '+str(name),body='\n'.join(lines) or 'ยังไม่พบงานที่เรียกใช้')
        self.o.reply('พบ '+str(len(history))+' ครั้งที่เรียกใช้',remember=False)

    def switch(self,name,rollback):
        with self.o.lock:
            old=self.active(name)
            previous=self.o.sql('SELECT * FROM programs WHERE alias=? AND version<? ORDER BY version DESC LIMIT 1',old['alias'],old['version'])
            if rollback:
                if not previous:raise work.Blocked('ยังไม่มีรุ่นก่อน')
                self.read(previous[0])
            self.o.db.execute('BEGIN IMMEDIATE')
            try:
                self.o.sql('UPDATE programs SET active=0 WHERE alias=?',old['alias'])
                if rollback:
                    self.o.sql('UPDATE programs SET active=1 WHERE alias=? AND version=?',old['alias'],previous[0]['version'])
                self.o.db.commit()
            except BaseException:
                self.o.db.rollback()
                raise
            self.o.set('withdrawn/'+old['alias'],old['version'])
            count=len(self.history(name,old['version']))
            action='ย้อนกลับเป็นรุ่น '+str(previous[0]['version']) if rollback else 'ปิดการใช้ '+name+' แล้ว'
            return action+(' · มี '+str(count)+' ผลลัพธ์ที่ใช้รุ่นเดิม' if count else '')

    def direct(self,brief):
        for t in sorted(self.catalog(),key=lambda t:-len(t['name'])):
            label=r'\s*'.join(map(re.escape,t['name'].replace(' ','')))
            match=re.match(r'^(?:ช่วย|ลอง|ขอให้|ขอ|ลองช่วย)?\s*'+label+
                           r'\s*(?:ให้หน่อย|ให้ที|ให้ด้วย)?\s*(?:จากรายการ|จากข้อความว่า|กับข้อมูล|ให้กับ|จากข้อมูล|จากไฟล์|กับ|ข้อมูลคือ|รายการคือ|ต่อไปนี้|ว่า)\s*(.+)$',brief,re.I)
            if match:return t['name'],match[1].strip()
        return None

    def explain(self,name,code=False):
        row=self.active(name)
        payload=self.read(row)
        title=f"{row['name']} · {runtimes.title(row['language'])} · รุ่น {row['version']}"
        desc=[row['purpose'],runtimes.title(row['language'])+' · '+runtimes.reason(row['language']),'เขียนโดย '+row['author']+' · ผ่าน '+str(len(payload['cases']))+' กรณี']
        if code:desc+=['',payload['source']]
        else:
            desc+=['','ข้อมูลที่ลองและผลที่ต้องการ']
            for i,t in enumerate(payload['cases'],1):
                desc.append(f"{i}. "+(t['input'][:170] or 'ข้อความว่าง')+'  →  '+(t['expected'][:170] or 'ข้อความว่าง'))
        self.o.emit('preview',kind='text',title=title,body='\n'.join(desc))
        self.o.reply(title+' ผ่าน '+str(len(payload['cases']))+' กรณีทดสอบ',remember=False)

    def show(self):
        rows=self.catalog()
        body='\n\n'.join(f"{r['name']} · {runtimes.title(r['language'])} · รุ่น {r['version']} · {r['author']} · ใช้แล้ว {r['uses']} ครั้ง\n{r['purpose']}" for r in rows)
        self.o.emit('preview',kind='text',title='เครื่องมือที่ทีมสร้างเอง',body=body or 'ยังไม่มีเครื่องมือที่ตรวจผ่าน')
        self.o.reply('มีเครื่องมือที่พร้อมใช้งาน '+str(len(rows))+' ตัว',remember=False)

def from_file(office,brief):
    hits=[p for base,p in projects.sources(office.profile().get('roots',''),('.json','.yaml','.yml'))
          if p.name.casefold() in brief.casefold() and p.suffix.lower() in ('.txt','.md','.csv','.tsv','.json','.yaml','.yml')]
    if len(hits)!=1:raise work.Blocked('ขอชื่อไฟล์เดียวที่อยู่ในแฟ้มโครงการ เช่น รายการ.csv')
    file=hits[0]
    if file.stat().st_size>950000:raise work.Blocked('ไฟล์ใหญ่เกินไป ลองแบ่งข้อมูล')
    try:return file.read_text(encoding='utf-8-sig')
    except UnicodeError as exc:raise work.Blocked('ไฟล์ต้องใช้ข้อความ UTF-8') from exc

def source_input(team,s):
    if s.get('automation') and s['tool']=='program':return None
    if isinstance(s.get('input'),str) and s['input'] in team.brief:return s['input']
    if 'จากไฟล์' in team.brief or 'กับไฟล์' in team.brief:return from_file(team.o,team.brief)
    for i in reversed(s['needs']):
        x=team.d['done'][str(i)]
        if x['tool'] in ('tests','implement','program'):continue
        p=team.resolve(x)
        if not p or p.stat().st_size>950000 or p.suffix not in ['.md','.txt','.csv','.json','.yaml']:raise work.Blocked('อ่านผลจากเพื่อนเป็นข้อความไม่ได้')
        text=p.read_text(encoding='utf-8-sig')
        if x['tool']=='browse':text='\n'.join(text.splitlines()[5:])
        return text
    _,data=split(team.brief)
    if data is not None:return data
    if s['tool']=='run_tool':
        direct=team.o.shelf.direct(team.brief)
        if direct:return direct[1]
        command=re.split(USE,team.brief,maxsplit=1)[-1].strip()
        who=team.o.shelf.match(command)
        if who:
            m=re.search(r'\s*'.join(map(re.escape,who.replace(' ',''))),command,flags=re.I)
            if m:
                data=re.sub(r'^(?:กับข้อมูล|กับ|โดยใช้ข้อมูล|ข้อมูล|ให้กับ|ว่า|ด้วย|จาก)\s*','',command[m.end():].strip()).strip()
                if data:return data
    return None

def produce(team,s,folder,who,n):
    purpose,sample=split(team.brief)
    if s.get('purpose'):purpose=s['purpose']
    ask=lambda spec,data,t:team.ask(who,spec,data,t)
    tool=s['tool']
    if tool=='recheck':return recheck(team,folder)
    if tool in ('tests','implement'):
        feedback=None
        failures={}
        retired=set()
        def draft(spec,payload,budget):
            nonlocal last
            candidate=ask(spec,payload,budget)
            last=languages.key(candidate.get('language'))
            if not last and isinstance(candidate.get('source'),str):last=languages.from_source(candidate['source'])
            return candidate
        last=''
        for _ in range(3):
            try:
                content=specimens(purpose,ask) if tool=='tests' else authored(purpose,draft,feedback,retired,team=team,who=who)
                return work.atomic(folder/('cases.json' if tool=='tests' else 'code.json'),dump(content)),(
                       'เตรียมกรณีทดสอบอิสระแล้ว' if tool=='tests' else 'เลือก '+runtimes.title(content['language'])+' เขียนเสร็จแล้ว รอทดสอบ')
            except lab.Invalid as exc:
                team.report(who,'จะปรับชุดตัวอย่างให้ตรวจผลได้ชัดขึ้น' if tool=='tests' else 'โปรแกรมฉบับแรกยังเปิดไม่ได้ จะตรวจรูปแบบแล้วเขียนแก้')
                if tool=='tests':purpose+='\nแก้ปัญหา '+str(exc)
                else:
                    feedback=dict(error=str(exc))
                    if runtimes.valid(last) and last not in languages.NAMES and not runtimes.options(purpose,(),team)[1]:
                        retired.add(last)
                    if last in languages.options(purpose):
                        failures[last]=failures.get(last,0)+1
                        if failures[last]>=2 and not languages.explicit(purpose):
                            retired.add(last)
                            team.report(who,runtimes.title(last)+' ยังเปิดไม่ได้ จะเปลี่ยนภาษาแล้วลองอีกวิธี')
        raise work.Blocked('ต้องระบุรูปแบบข้อมูลเข้าและผลที่ต้องการให้ชัดขึ้น')
    data=source_input(team,s)
    shelf=team.o.shelf
    if tool=='run_tool':
        existing=[team.d['done'][str(i)] for i in s['needs'] if team.d['done'][str(i)]['tool']=='program']
        if existing:name=json.loads((team.resolve(existing[-1]).parent/'installed.json').read_text(encoding='utf8'))['name']
        else:
            direct=shelf.direct(team.brief)
            name=s.get('name') or (direct[0] if direct else shelf.match(team.brief) or shelf.match(s['task']))
        if not name:raise work.Blocked('ยังไม่พบเครื่องมือชื่อนี้ ลองพูดว่า ขอดูเครื่องมือ')
        if data is None:raise work.Blocked('ยังไม่มีข้อมูลให้ลอง พูดชื่อเครื่องมือแล้วตามด้วยคำว่า กับ และข้อมูล')
        result=shelf.use(name,data,team.guard,(team.j,n,folder))
        row=json.loads((folder/'receipt.json').read_text(encoding='utf8'))
        return work.atomic(folder/'result.txt',result),f"ใช้ {name} รุ่น {row['version']} ได้ผล {len(result)} ตัวอักษร"
    parts={team.d['done'][str(i)]['tool']:team.d['done'][str(i)] for i in s['needs']}
    if not {'implement','tests'}<=parts.keys():raise work.Blocked('ต้องมีโปรแกรมและตัวอย่างจากคนตรวจ')
    def read_part(x):
        path=team.resolve(parts[x])
        if not path:raise work.Blocked('ข้อมูลของทีมเปลี่ยนหลังตรวจ')
        return json.loads(path.read_text(encoding='utf8'))
    code,cases=read_part('implement'),read_part('tests')
    author=parts['implement']['who']
    rule=quality.contract(purpose)
    audited=folder/'verified-tests.json'
    identity=hashbytes(dump([purpose,parts['implement']['hash'],parts['tests']['hash'],rule]).encode())
    def memo(path,payload):
        token=hashbytes(payload.encode())
        with team.o.lock:
            team.guard()
            work.atomic(path,payload)
            team.d.setdefault('trial_files',{})[str(path.relative_to(team.dir))]=[identity,token]
            team.save()
    def verified(path):
        expected=team.d.get('trial_files',{}).get(str(path.relative_to(team.dir)))
        if not expected or not projects.safe(path) or path.stat().st_size>1800000:return None
        text=path.read_bytes()
        return json.loads(text) if [identity,hashbytes(text)]==expected else None
    cache=verified(audited)
    new_audit=cache is None
    if not new_audit:
        cases=cache['cases']
    else:
        checked,notes=quality.audit(purpose,cases)
        # A malformed iterator is a program error. Do not let its empty matches change a test.
        if quality.line_iterator(purpose,code):extra=[]
        else:checked,extra=quality.dispute(purpose,checked,code['source'],ask,code.get('language','javascript'),evaluate=lambda values:runtimes.execute(code,values,team.o,team.guard))
        notes.extend(extra)
        if notes:team.report(who,'ทวนข้อสอบกับโจทย์แล้ว แก้คำตอบอ้างอิง '+str(len(notes))+' ข้อก่อนแก้โปรแกรม')
        cases=quality.item_tests(purpose,checked)
        memo(audited,dump(dict(cases=cases,corrections=notes)))
    seen=set()
    log=folder/'repairs.json'
    changes=verified(log) or []
    if new_audit and changes:
        work.atomic(folder/'before-audit.json',dump(changes))
        changes=[]
        memo(log,'[]')
    if changes and 'code' in changes[-1]:code=changes[-1]['code']
    seen.update(x['hash'] for x in changes)
    avoid=set(x['retired'] for x in changes if x.get('retired'))
    while True:
        team.guard()
        lang=code.get('language','javascript')
        digest=hashbytes(code['source'].encode())
        try:
            team.report(who,f"ทดลอง {runtimes.title(lang)} {len(cases)} ชุด แล้วสลับลำดับตรวจซ้ำ")
            passed=check(code['source'],cases,lang,payload=code,office=team.o,guard=team.guard)
            actual=runtimes.execute(code,[data],team.o,team.guard)[0] if data is not None else None
            if data is not None:
                if not isinstance(actual,str):raise lab.Invalid('ต้องคืนผลเป็นข้อความ')
                quality.validate(rule,data,actual)
            break
        except lab.Invalid as e:
            duplicate=digest in seen
            fixed=bool(runtimes.options(purpose,(),team)[1])
            other=quality.alternative(rule,code) if changes and code.get('method')!='rule-recovery' else None
            if not other:other=quality.line_iterator(purpose,code)
            if not other and not rule:other=quality.mapping(purpose,code,cases)
            if other:
                if other.get('method')=='line-recovery':team.report(who,'วิธีแรกอ่านเฉพาะตัวขึ้นบรรทัดใหม่ จะลองอ่านเนื้อหาทีละบรรทัดแล้วทดสอบทั้งหมด')
                else:team.report(who,'แยกทำทีละรายการแล้วตรวจผลรวมอีกครั้ง' if other.get('method')=='map-recovery' else 'วิธีเดิมยังไม่ผ่าน ขอเปลี่ยนมาเขียนตามกติกาที่ตรวจได้ทีละข้อ')
                next_code=other
            elif (duplicate and (sum(x['hash']==digest for x in changes)>=2 if fixed else
                                (lang in avoid or len(avoid)>=len(languages.options(purpose))-1))
                  or len(changes)>=7 or code.get('method')=='rule-recovery'):
                raise work.Blocked('โปรแกรมแก้ซ้ำและยังไม่ผ่าน ขอรูปแบบคำตอบตัวอย่างเพิ่ม')
            else:
                team.report(who,'ผลทดลองยังไม่ตรง ขอแก้ตามข้อผิดพลาดแล้วลองใหม่')
                failure=dict(previous_language=lang,previous_source=code['source'],error=str(e),earlier_errors=[x['error'] for x in changes[-2:]])
                if duplicate and fixed:
                    failure['guidance']='The last repair repeated identical broken source. Discard it. Use a genuinely different, simpler algorithm in the required language. Separate statements using line breaks. Verify each provided example.'
                    failure.pop('previous_source')
                    failure['examples']=cases[:3]
                    team.report(who,'วิธีเดิมเจอข้อผิดพลาดซ้ำ จะลองเขียนใหม่อีกวิธีด้วยภาษาเดิม')
                elif duplicate:
                    avoid.add(lang)
                    failure['guidance']='This approach repeated the exact same failed code. Start fresh using a different available language.'
                    failure.pop('previous_source')
                    team.report(who,'แนวเดิมให้ผลซ้ำ ขอใช้ภาษาอื่นแล้วทวนโจทย์เดิม')
                elif lang=='lua' and 'บรรทัด' in purpose:
                    failure['guidance']='Use ONLY for line in lines(input) do ... end to split lines. No gmatch, pattern or tokenizer needed.'
                for attempt in range(3):
                    try:
                        next_code=authored(purpose,ask,failure,avoid,team=team,who=who)
                        break
                    except lab.Invalid as exc:
                        failure['syntax_error']=str(exc)
                else:raise work.Blocked('โปรแกรมแก้ซ้ำและยังไม่ผ่าน ขอรูปแบบคำตอบตัวอย่างเพิ่ม')
            seen.add(digest)
            next_code['name']=code['name']
            if next_code.get('language',lang)!=lang:
                team.report(who,'เปลี่ยนวิธีไปใช้ '+runtimes.title(next_code['language'])+' แล้วทดสอบชุดเดิมทั้งหมด')
            changes.append(dict(hash=digest,code=next_code,error=str(e),retired=lang if lang in avoid else ''))
            memo(log,dump(changes))
            code=next_code
    team.guard()
    update=bool(re.search(r'อัปเดต|ปรับปรุง|อัพเดต|แก้ไขเครื่องมือ|แก้ไขล่าสุด',team.brief))
    if s.get('automation'):
        update=False
    if rule:code['contract']=rule
    with team.o.lock:
        if s.get('automation') and not given(purpose):
            # Keep automatic names pronounceable and stable across a restart.
            previously=team.o.sql("SELECT name FROM programs WHERE job=? AND rev=? AND step=?",team.j['id'],team.j['rev'],n)
            if previously:code['name']=previously[0]['name']
            else:
                base=code['name'][:30].strip()
                used={row['alias'] for row in team.o.sql("SELECT DISTINCT alias FROM programs")}
                names=['สอง','สาม','สี่','ห้า','หก','เจ็ด','แปด','เก้า','สิบ']
                name=base
                i=0
                while ident(name) in used:
                    name=base+' แบบ'+(names[i] if i<len(names) else str(i+2))
                    i+=1
                code['name']=name
        row=shelf.install(code,cases,author,team.j,n,team.guard,update)
    if s.get('automation'):
        import office_flow
        team.o.set(office_flow.signature(purpose),dict(name=row['name'],hash=row['source_hash']))
    proof=dict(name=row['name'],language=lang,version=row['version'],cases=passed,repairs=len(changes),hash=row['source_hash'])
    work.atomic(folder/'installed.json',dump(proof))
    name=row['name']
    msg=f"ติดตั้ง {name} ({runtimes.title(lang)}) รุ่น {row['version']} แล้ว · ผ่าน {passed} ชุด ทดสอบซ้ำครบ"
    body=[msg,code['purpose'],f"เขียนโดย {author} · เตรียมข้อมูลทดสอบโดย {parts['tests']['who']} · แก้โปรแกรม {len(changes)} ครั้ง",
          'ทุกคนเรียกใช้ได้ เช่น “ใช้เครื่องมือ '+name+' กับ …”']
    if 'runtime' in code:
        b=code['runtime']
        body+=['ตัวรัน '+b['package']+' '+b['version']+' · ตรวจไฟล์และทดสอบในพื้นที่แยกของ Windows']
    if code.get('method')=='line-recovery':body+=['แก้วิธีอ่านข้อมูลทีละบรรทัดแล้วทดสอบอีกครั้ง']
    if code.get('method')=='rule-recovery':body+=['ฉบับสุดท้ายสร้างจากกติกาที่ตรวจได้ หลังวิธีแรกยังให้ผลไม่ครบ']
    if actual is not None:
        replay=shelf.use(name,data,team.guard,(team.j,n,folder))
        if replay!=actual:raise work.Blocked('ทวนผลหลังติดตั้งไม่ผ่าน')
        work.atomic(folder/'sample.txt',actual)
        body+=['', 'ผลจากข้อมูลที่ให้มา',actual]
    return work.atomic(folder/'tool.md','\n'.join(body)),msg

def review(team,s,path):
    tool=s['tool']
    if tool=='program':
        info=json.loads((path.parent/'installed.json').read_text(encoding='utf8'))
        row=team.o.shelf.active(info['name'])
        if row['version']!=info['version'] or row['source_hash']!=info['hash']:raise work.Blocked('รุ่นที่ตรวจไม่ใช่รุ่นที่กำลังใช้')
        data=team.o.shelf.read(row)
        try:check(data['source'],data['cases'],row['language'],payload=data,office=team.o,guard=team.guard)
        except lab.Invalid as exc:raise work.Blocked('ตรวจโปรแกรมหลังติดตั้งไม่ผ่าน') from exc
        proof=f"เปิดรุ่น {row['version']} จากคลัง ทดสอบซ้ำผ่าน {len(data['cases'])} ชุด"
    elif tool=='recheck':
        evidence=json.loads((path.parent/'comparison.json').read_text(encoding='utf8'))
        for x in evidence:
            if x.get('new') and hashbytes((path.parent/x['new']).read_bytes())!=x['hash']:
                raise work.Blocked('ผลการตรวจซ้ำเปลี่ยนไป')
        proof='เปิดฉบับแก้แล้ว เก็บไฟล์ต้นฉบับไว้ครบ'
    elif tool=='run_tool':
        info=json.loads((path.parent/'receipt.json').read_text(encoding='utf8'))
        row=team.o.shelf.active(info['name'])
        if (info['digest']!=hashbytes(path.read_bytes()) or info['version']!=row['version'] or info.get('source')!=row['source_hash']
                or info.get('input')!=hashbytes(path.with_name('original.txt').read_bytes())):
            raise work.Blocked('ผลลัพธ์ ต้นฉบับ หรือรุ่นเครื่องมือเปลี่ยนไป บอกให้ทำต่อเพื่อตรวจใหม่')
        team.o.shelf.read(row)
        proof='ผลการรันสองรอบตรงกับไฟล์ที่ส่ง'
    elif tool=='tests':proof='มีชุดทดสอบก่อนเปิดดูโปรแกรม'
    else:proof='มีโปรแกรมแยกจากตัวอย่างของผู้ตรวจ'
    return dict(ok=True,proof=proof)

def recheck(team,folder):
    """Compare against snapshots, not the current source file. Never replay an external action."""
    shelf=team.o.shelf
    name=shelf.match(team.brief)
    if not name:raise work.Blocked('ยังไม่มีรุ่นที่เปิดใช้สำหรับตรวจซ้ำ')
    active=shelf.active(name)
    version=team.o.get('withdrawn/'+active['alias'])
    if not version:
        past=team.o.sql("SELECT max(version) AS v FROM programs WHERE alias=? AND version<?",active['alias'],active['version'])
        version=past[0]['v']
    if not version or version==active['version']:raise work.Blocked('ยังไม่มีรุ่นอื่นให้เทียบกับรุ่นปัจจุบัน')
    records=shelf.history(name,version)
    rows=[]
    lines=[f"{name} · เปรียบเทียบจากต้นฉบับที่เคยใช้กับรุ่น {version} โดยใช้รุ่น {active['version']}",
           'เก็บไฟล์เดิมครบ และยังไม่ได้แก้งานที่เผยแพร่ภายนอก']
    for r in records:
        team.guard()
        mark=f"งาน {r['job']} ฉบับ {r['rev']} ขั้น {r['step']}"
        path=(team.o.output/r['input_path']).resolve()
        row=dict(job=r['job'],rev=r['rev'],step=r['step'])
        rows.append(row)
        if not path.is_relative_to(team.o.output) or not path.is_file() or hashbytes(path.read_bytes())!=r['input_hash']:
            lines.append(mark+' · ไม่มีต้นฉบับที่ยืนยันได้')
            row['skip']=True
            continue
        value=path.read_bytes().decode('utf8')
        if shelf.active(name)['version']!=active['version']:raise work.Blocked('มีการเปลี่ยนรุ่น ขอให้ตรวจซ้ำ')
        revised=shelf.use(name,value,team.guard)
        checksum=hashbytes(revised.encode())
        if checksum==r['output_hash']:
            lines.append(mark+' · ผลเท่าเดิม')
        else:
            new=f"revised-{r['job']}-{r['rev']}-{r['step']}.txt"
            work.atomic(folder/new,revised)
            row.update(new=new,hash=checksum)
            lines.append(mark+' · ผลต่างกัน เก็บฉบับคำนวณใหม่ไว้ที่ '+new)
    if not rows:lines.append('ไม่พบผลที่ต้องทวน')
    work.atomic(folder/'comparison.json',dump(rows))
    return work.atomic(folder/'compare.md','\n'.join(lines)),f"ตรวจ {len(rows)} รายการ · ผลต่างกัน {sum('new' in x for x in rows)} รายการ"
