"""Connect staff-generated programs to installed interpreters through the Windows AppContainer host."""
from __future__ import annotations
import os,re,struct,dotnet_tools as clr,toolchains as tc
from pathlib import Path
import capsule,choose_tool,free_catalog,installed_runner,lab,languages,native_setup as setup
import windows_apps as apps,winrepo as repo,work,runtime_archive

NAME=r'[a-z][a-z0-9+#.-]{0,27}'
EXT=r'[a-z0-9][a-z0-9_+-]{0,11}'
SHELL={'cmd','powershell','pwsh','mshta','cscript','wscript','reg','rundll32','bitsadmin',
       'msiexec','regsvr32','wsl','sh','bash','shell','zsh','bat','vbs','ps1','exe','com','dll','msi','sys'}
# These are hints for syntax and nonstandard command names. New languages do not require an entry.
HINTS={
    'ruby':"Ruby script. Read the entire input with s = STDIN.read. End with STDOUT.write(result.to_s) without a newline. Use built-in Array, String and Hash. Separate each statement with a newline. Put STDOUT.write on its own line. Prefer .map, .reject, .uniq. No gems, no require, no run() wrapper.",
    'typescript':"TypeScript for Node.js. Use const s: string = require('node:fs').readFileSync(0,'utf8'); and process.stdout.write(String(result)); use erasable types only, no external modules or wrapper.",
    'php':"Start with <?php and read stream_get_contents(STDIN). Use echo to return the plain string. Never add an unmatched brace, code wrapper or closing tag. End each statement with a semicolon.",
}
HINTS.update({k:v+clr.EXTRA for k,v in clr.HINTS.items()})
HINTS.update({k:v+' '+tc.EXTRA for k,v in tc.HINTS.items()})
PRESETS={'typescript':('OpenJS.NodeJS.LTS','node','ts'),'ruby':('Ruby','ruby','rb'),'php':('PHP','php','php')}
DEFAULT="Standalone script for the given language. Read all UTF-8 standard input (stdin) including line breaks. Write only the result to stdout without an extra newline. Builtins only, no shell, no files or network."
PROPOSE=("If the task needs a different programming language, you may select any suitable standalone script interpreter. "
         'Return its language and a runtime object {"product":"official name","command":"interpreter basename","extension":"source extension without dot"}. '
         "No commands, URLs, arguments, paths or installation instructions. For external languages write a complete stdin/stdout script. "
         "Prefer an available working solution if equally suitable.")
def title(lang):return tc.TITLES[lang] if lang in tc.TITLES else clr.COMPILERS[lang][0] if lang in clr.COMPILERS else languages.NAMES.get(lang,{'typescript':'TypeScript','php':'PHP'}.get(lang,lang.capitalize()))
def guide(lang):return languages.HINTS.get(lang,HINTS.get(lang,title(lang)+'. '+DEFAULT))
def reason(lang):return languages.REASON.get(lang,'ทำงานในพื้นที่แยกด้วยตัวรันที่ตรวจรุ่นแล้ว')

def canonical(value):
    if not isinstance(value,str):return ''
    value=apps.ALIASES.get(value,value).strip().lower()
    return languages.key(tc.ALIASES.get(value,clr.ALIASES.get(value,value)))

def valid(lang):
    return isinstance(lang,str) and bool(re.fullmatch(NAME,lang) and lang not in SHELL and not lang.endswith('.'))

def instruction(goal):
    """Recognize language directives, not examples, formats, variable names, or filenames."""
    goal=re.sub(r'visual\s+basic(?:\s*\.net)?','VBNet',goal,flags=re.I)
    aliases='|'.join(map(re.escape,sorted(apps.ALIASES,key=len,reverse=True)))
    token=r'(?:'+aliases+r'|ไพทอน|ไพธอน|ลูอา|จาวาสคริปต์|เอสคิวแอล|[a-z][a-z0-9#+.-]{0,27})(?![a-z0-9#+.-])'
    prefix=r'(?:เขียน(?:โค้ด|โปรแกรม|สคริปต์)?(?:ด้วย|เป็น)?|ใช้|ด้วย|เลือก(?:ใช้|ระหว่าง)?|ภาษา)\s*(?:ภาษา(?:โปรแกรม)?)?\s*'
    wanted=[];excluded=set()
    for m in re.finditer('(?:'+languages.NEGATIVE+'(?:'+prefix+')?|'+prefix+')('+token+')',goal,re.I):
        more=goal[m.end():]
        values=[m[1]]
        while following:=re.match(r'\s*(?:หรือ|และ|กับ|,|/)\s*(?:ภาษา)?\s*('+token+')',more,re.I):
            values.append(following[1])
            more=more[following.end():]
        for raw in values:
            lang=canonical(raw)
            if (not valid(lang) or lang in choose_tool.COMMON|choose_tool.STOP|
                {'input','output','ascii','thai','english','unicode','utf-8','utf8','api','ai','aii','url','regex','http','https','id','json','strings','zip','uppercase','lowercase','true','false'}):continue
            if lang not in HINTS and lang not in languages.NAMES and raw not in apps.ALIASES and not re.search('ภาษา|เขียนด้วย|เลือกใช้',m[0]):continue
            if re.match(languages.NEGATIVE,m[0]):excluded.add(lang)
            elif lang not in wanted:wanted.append(lang)
    return [x for x in wanted if x not in excluded],excluded

def enabled(team):
    return bool(team and hasattr(getattr(team,'o',None),'windows') and team.o.windows.allowed())

def remember(o,binding):
    with o.lock:
        saved=o.get('ready-interpreters',{})
        saved[binding['language']]=dict(binding=binding,digest=apps.digest(binding))
        o.set('ready-interpreters',saved)

def available(o):
    if not hasattr(o,'windows') or not o.windows.allowed():return []
    removed={x['id'] for x in o.windows.status() if not x['enabled']}
    saved=o.get('ready-interpreters',{})
    items=[lang for lang,row in saved.items() if valid(lang) and row['binding']['package'] not in removed]
    items.extend(r['language'] for r in o.shelf.catalog() if r['language'] not in languages.NAMES and r['language'] not in saved)
    for item in o.windows.status():
        if not item['enabled']:continue
        lang=canonical(item['name'])
        if lang in item['commands'] and valid(lang):items.append(lang)
    return list(dict.fromkeys(items))[:16]

def options(goal,avoid,team):
    base=list(languages.options(goal))
    wanted,excluded=instruction(goal)
    if not wanted and re.search('ภาษาที่ต้องคอมไพล์|ภาษาคอมไพล์|คอมไพล์เป็นโปรแกรม',goal):
        wanted=[k for k in [*clr.COMPILERS,*tc.BUILTIN] if k not in excluded]
    extra=any(k not in languages.NAMES for k in wanted)
    if extra and not enabled(team) and not any(k in languages.NAMES for k in wanted):
        raise work.Blocked('ต้องเปิดสิทธิ์ตัวรัน Windows ก่อนใช้ภาษาที่ขอ')
    if extra:base=[k for k in wanted if k in languages.NAMES or enabled(team)]
    required=base[0] if len(base)==1 else ''
    flexible=enabled(team) and not wanted and not required
    if flexible:base+=available(team.o)
    choices=[k for k in dict.fromkeys(base) if k not in excluded and k not in avoid]
    preferred=languages.preference(goal)
    if preferred in choices:choices.remove(preferred);choices.insert(0,preferred)
    return choices,required,excluded,flexible

def descriptor(lang,proposal):
    if not valid(lang):raise lab.Invalid('ชื่อภาษาที่ขอไม่ถูกต้อง')
    if not isinstance(proposal,dict) or set(proposal)-{'product','command','extension'}:
        raise lab.Invalid('ระบุได้เฉพาะชื่อโปรแกรม ชื่อตัวรัน และนามสกุล')
    product,command,ext=PRESETS.get(lang,(title(lang),lang,''))
    if lang not in PRESETS:
        product=proposal.get('product') or product
        command=proposal.get('command') or command
        ext=proposal.get('extension') or ext
    if (not all(isinstance(s,str) for s in (product,command,ext)) or not re.fullmatch(repo.WORD,product)
            or not re.fullmatch(repo.COMMAND,command.lower()) or command.lower() in SHELL or
            (ext and (not re.fullmatch(EXT,ext.lower()) or ext.lower() in SHELL))):
        raise lab.Invalid('คำขอภาษาต้องไม่มีคำสั่ง ตัวเลือก หรือตำแหน่งไฟล์')
    return product,command.lower(),ext.lower()

def validate_choice(item,meta,lang,command,ext):
    tags=meta['tags']
    evidence=' '.join([item['name'],item['description'],*tags]).casefold()
    if (not re.search(r'\b(?:language|programming|scripting|runtime|compiler|interpreter|javascript|programming-language)\b',evidence) or
        not (lang in evidence or lang==command or lang in PRESETS) or command not in meta['commands']):
        raise repo.Ineligible('ข้อมูลผู้พัฒนาไม่ยืนยันว่าโปรแกรมนี้รันภาษาที่เลือกได้')
    if meta['suffixes'] and ext and ext not in meta['suffixes'] and lang not in PRESETS:
        raise repo.Ineligible('ตัวรันไม่ได้ประกาศนามสกุลภาษาที่เลือก')
    selected=ext or next((x for x in meta['suffixes'] if x not in SHELL),'')
    if not selected or not re.fullmatch(EXT,selected) or selected in SHELL:raise repo.Ineligible('ไม่พบนามสกุลสคริปต์ที่ยืนยันได้')
    return selected

def bind(team,who,lang,proposal,goal,*,check_only=False,libraries=None,link=None):
    if not enabled(team):raise work.Blocked('ปิดการใช้ภาษาเพิ่มเติมบน Windows อยู่')
    if lang in clr.COMPILERS:
        no_install=check_only or any(choose_tool.no_install(x) or re.search(repo.NEGATIVE,x,re.I) for x in (goal,team.brief))
        return clr.bind(team,who,lang,clr.packages(goal,[] if libraries is None else libraries),no_install)
    saved=team.o.get('ready-interpreters',{}).get(lang)
    previous=saved and saved['binding'].get('origin') in tc.ORIGINS
    if lang in tc.BUILTIN or isinstance(proposal,dict) and 'compiler' in proposal or previous and not proposal:
        no_install=check_only or any(choose_tool.no_install(x) or re.search(repo.NEGATIVE,x,re.I) for x in (goal,team.brief))
        if previous and not proposal and not libraries and not link and not re.search(clr.LIBRARY,goal,re.I):
            b=saved['binding']
            if saved['digest']!=apps.digest(b):raise repo.Ineligible('ข้อมูลชุดภาษาเดิมเปลี่ยนไป')
            if b['origin']=='alpine':b=tc.effective(dict(language=lang,runtime=b),team.o,team.guard,no_install)
            resolve(dict(language=lang,runtime=b),team.o,team.guard)
            return b
        if previous and not proposal:
            proposal={k:v for k,v in saved['binding']['recipe'].items() if k not in ('libraries','link')}
        if re.search(r'(?:ห้าม|ไม่(?:ต้อง|ให้)?)\s*(?:ติดตั้ง|ใช้|เพิ่ม)?\s*(?:ไลบรา|library|nuget)',goal,re.I):
            if libraries or link:raise lab.Invalid('Use the standard library only')
            libraries=[]
        elif not libraries:libraries=[s.lower() for s in re.findall(clr.LIBRARY,goal,re.I)]
        return tc.bind(team,who,lang,proposal,libraries,link,no_install)
    if libraries or link:raise lab.Invalid('ต้องใช้ชุดภาษาที่รองรับไลบรารี')
    product,command,ext=descriptor(lang,proposal)
    apps_store=team.o.windows
    def guard():apps_store.check(team.guard)
    def report(msg):team.report(who,msg)
    def validate(item,meta):return validate_choice(item,meta,lang,command,ext)
    guard()
    report('กำลังเตรียมตัวรัน '+title(lang)+' สำหรับงานนี้')
    saved=team.o.get('ready-interpreters',{}).get(lang)
    if saved:
        binding=saved['binding']
        if saved['digest']!=apps.digest(binding):raise repo.Ineligible('รายละเอียดตัวรันที่บันทึกเปลี่ยนไป')
        if not proposal or binding['command']==command:
            resolve(dict(language=lang,runtime=binding),team.o,team.guard)
            report('ตรวจรุ่นเดิมของ '+title(lang)+' แล้ว')
            return binding
    # A named program is never substituted by an unrelated package with the same command.
    cached=apps.find_local(product)
    private=next((row for row in apps_store.status() if row['private'] and apps.matches(product,row)),None)
    if not cached and not private and ext and os.name=='nt':
        existing=installed_runner.existing(command,guard,report)
        if existing:
            guard()
            return dict(existing,language=lang,command=command,extension=ext)
    no_install=check_only or any(choose_tool.no_install(x) or re.search(repo.NEGATIVE,x,re.I) for x in (goal,team.brief))
    record,new=apps_store.ensure('ตัวรัน '+title(lang),who,team.j['id'],team.guard,report,name=product,
                                  command=command,check_only=no_install,preflight=validate)
    item=record['item']
    ext=validate(item,record['meta'])
    rel=next((p for p in record['files'] if Path(p).stem.casefold()==command),None)
    if not rel or Path(rel).parent.as_posix() not in record['modules']:
        raise repo.Ineligible('ติดตั้งแล้ว แต่ยังแยกตัวรันจากโปรแกรมนี้ไม่ได้')
    action=('ติดตั้งเฉพาะออฟฟิศ · ' if record.get('private') else 'ติดตั้งใน Windows · ') if new else 'ใช้โปรแกรมเดิม · '
    report(action+item['name']+' '+item['version'])
    return dict(origin='developer',package=item['id'],version=item['version'],sha256=record['files'][rel],
                record=apps.digest(record),language=lang,command=command,extension=ext)

def extension(code):
    lang=code.get('language','javascript')
    if lang in languages.NAMES:return languages.SUFFIX[lang]
    b=code.get('runtime')
    if isinstance(b,dict) and b.get('origin') in tc.ORIGINS and b.get('language')==lang:return tc.extension(b)
    if lang in clr.COMPILERS and isinstance(b,dict) and b.get('language')==lang:return clr.extension(b)
    if (not valid(lang) or not isinstance(b,dict) or lang!=b.get('language') or not repo.safe_id(b.get('package'))
        or b.get('origin') not in ('developer','registered') or not re.fullmatch(repo.VER,b.get('version',''))
        or not re.fullmatch('[0-9a-f]{64}',b.get('sha256','')) or not re.fullmatch(repo.COMMAND,b.get('command',''))
        or b['command'] in SHELL or not re.fullmatch(EXT,b.get('extension','')) or b['extension'] in SHELL
        or b['origin']=='developer' and not re.fullmatch('[0-9a-f]{64}',b.get('record',''))):
        raise ValueError('ข้อมูลตัวรันไม่ครบ')
    return b['extension']

def resolve(code,o,guard):
    ext=extension(code)
    b=code['runtime']
    if b['origin'] in tc.ORIGINS:return tc.resolve(code,o,guard)
    if b['language'] in clr.COMPILERS:return clr.resolve(code,o,guard)
    package=b['package']
    o.windows.check(guard,package)
    if b['origin']=='registered':
        return installed_runner.locate(b),{}
    record=o.windows.read(package,guard,b['record'])
    validate_choice(record['item'],record['meta'],b['language'],b['command'],ext)
    for rel,digest in record['files'].items():
        if Path(rel).stem.casefold()==b['command'] and digest==b['sha256'] and b['version']==record['item']['version']:
            root=runtime_archive.parent(o,record['item']) if record.get('private') else setup.verify(record) if record['item'].get('scope')=='machine' else setup.destination(package)
            path=setup.executable(root,rel)
            return path,record['modules'][Path(rel).parent.as_posix()]
    raise repo.Ineligible('ตัวรันไม่ตรงกับโปรแกรมของงานนี้')

def execute(code,inputs,o,guard):
    lang=code.get('language','javascript')
    if lang in languages.NAMES:return lab.run(code['source'],inputs,lang)
    if (not isinstance(code.get('source'),str) or not code['source'].strip() or len(code['source'])>lab.MAX_CODE
        or not isinstance(inputs,list) or not 1<=len(inputs)<=16 or any(not isinstance(x,str) for x in inputs)):
        raise lab.Invalid('ขนาดโปรแกรมหรือชนิดข้อมูลไม่ถูกต้อง')
    if isinstance(code.get('runtime'),dict) and code['runtime'].get('origin') in tc.ORIGINS:
        extension(code)
        return tc.execute(code,inputs,o,guard)
    if lang in clr.COMPILERS:
        extension(code)
        return clr.execute(code,inputs,o,guard)
    try:
        path,modules=resolve(code,o,guard)
        b=code['runtime']
        deps=''.join(v+' '+k+'\n' for k,v in sorted(modules.items())).encode('ascii')
        source=code['source'].encode('utf8')
        header=struct.pack('<II',len(deps),len(source))+deps+source
        raw=[x.encode('utf8') for x in inputs]
        if len(header)+sum(map(len,raw))>lab.MAX_BYTES:raise lab.Invalid('ข้อมูลทดสอบมีขนาดใหญ่เกินกำหนด')
        argv={'ruby':['--disable-gems','-EUTF-8:UTF-8'],'node':['--no-warnings','--preserve-symlinks','--preserve-symlinks-main'],
              'php':['-n','-d','display_errors=stderr']}.get(b['command'],[])
        outputs=[];size=0
        for data in raw:
            o.windows.check(guard,b['package'])
            output=capsule.run(path,b['sha256'],argv,header+data,copy_as='script-'+b['extension'])
            size+=len(output)
            if size>lab.MAX_BYTES:raise lab.Invalid('ผลลัพธ์เกินกำหนด')
            outputs.append(output.decode('utf8').replace('\r\n','\n'))
        o.windows.check(guard,b['package'])
        return outputs
    except capsule.ScriptError as exc:raise lab.Invalid(title(lang)+' · '+str(exc)) from exc
    except (UnicodeError,free_catalog.Unavailable) as exc:raise lab.Invalid('โปรแกรม '+title(lang)+' ทำงานไม่สำเร็จในพื้นที่แยก ตรวจการอ่าน stdin การเขียน stdout และใช้เฉพาะฟังก์ชันพื้นฐาน') from exc
