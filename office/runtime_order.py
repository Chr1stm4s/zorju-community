"""A short spoken order to prepare a language uses the same validation path as writing a tool."""
from __future__ import annotations
import re
import choose_tool,lab,languages,runtimes as rt,winrepo as repo,windows_apps as apps,work

ECHO={
    'python':'def run(input):\n    return input',
    'javascript':'function run(input) { return input; }',
    'lua':'function run(input) return input end',
    'sql':'SELECT :input',
    'ruby':'STDOUT.write(STDIN.read)',
    'php':'<?php echo stream_get_contents(STDIN);',
    'typescript':"const text: string = require('node:fs').readFileSync(0,'utf8'); process.stdout.write(text);"
}
ECHO.update(rt.clr.ECHO)
ECHO.update(rt.tc.ECHO)
PLAN="""Choose a free Windows x64 interpreter OR a local Windows x64 compiler for the requested programming language.
Write only a tiny standalone UTF-8 echo program. Read all of stdin, write exactly those same bytes to stdout.
Use the language standard library, no installed packages, file operations or networking.
Return JSON {"source":"complete script","runtime":{"product":"product name","command":"interpreter basename","extension":"source file extension"}}.
Use simple names only. Do not provide any installer, shell commands, paths or URLs. For compiled languages use this runtime schema instead. """+rt.tc.EXTRA
COMPILE_PLAN="""Find a free Windows x64 compiler for the requested language. Reply with JSON only, required fields:
{"source":"complete minimal echo program","runtime":{"compiler":"compiler basename","packages":["real Scoop Main ZIP package ID"],"extension":"ext","args":["{source}","-o","{out}"]}}.
The extension field is the standard SOURCE file suffix without the dot, never exe. The compiler is the actual executable basename. Use one bare Scoop package ID (lowercase letters, numbers, hyphen). Never a repository owner/name, URL, executable path or file. Use the compiler's actual argument order, including any required build subcommand. Always use placeholders {source} and {out}, no paths, no script runner.
Include the language's full required program structure, including package or module declaration, entry point and imports. Use standard stream library APIs to copy stdin to stdout. If sdk_examples contains a direct copy call from the installed SDK use that exact API in your main function, with its required imports. No file paths. Do not include explicit command lines."""
def challenge(program,o,guard):
    inputs=['Zorju 84','OK, ชา','']
    actual=rt.execute(program,inputs,o,guard)
    if actual!=inputs:raise lab.Invalid('ผลทดลองรับส่งข้อความไม่ตรงกัน')

def prepare(team,folder,who,name,check):
    feedback={}
    for attempt in range(3):
        try:return trial(team,folder,who,name,check,feedback)
        except (lab.Invalid,repo.Ineligible) as exc:
            if check or not team.model or not feedback.get('previous') or attempt==2:
                raise repo.Ineligible('ยังไม่ผ่านการตรวจชุดภาษา · '+str(exc)[:380]) from exc
            feedback['error']=str(exc)[:480]
            team.report(who,'วิธีแรกยังไม่ผ่าน จะปรับตัวอย่างหรือชุดคอมไพเลอร์จากข้อผิดพลาดแล้วลองใหม่')

def trial(team,folder,who,name,check,feedback):
    lang=rt.canonical(name)
    if not rt.valid(lang):raise repo.NoProduct('ยังจับชื่อภาษาจากคำขอไม่ได้')
    program=dict(language=lang,source=ECHO.get(lang))
    proposal={}
    saved=team.o.get('ready-interpreters',{}).get(lang)
    if not program['source'] and saved and saved['binding'].get('origin') in rt.tc.ORIGINS:
        program['source']=team.o.get('echo/'+apps.digest(saved['binding']))
    if not program['source']:
        if not team.model:raise repo.NoProduct('ต้องใช้โมเดลในเครื่องช่วยตรวจตัวรันของภาษานี้')
        compiled=bool(re.search('คอมไพเลอร์|compiler',team.brief,re.I))
        if compiled and 'sdk_examples' not in feedback and team.o.windows.allowed():
            try:feedback['sdk_examples']=rt.tc.sdk.stream_examples(lang,lambda:team.o.windows.check(team.guard))
            except (OSError,ValueError,repo.Ineligible):feedback['sdk_examples']=[]
        request=dict(language=lang,compiled=compiled,**feedback)
        result=team.ask(who,(COMPILE_PLAN if compiled else PLAN)+' Return a full, compilable echo source as source. Read the entire byte stream including spaces and empty input. No prompt or extra newline. Use byte copying. Fix previous errors if any.',apps.encode(request),1100)
        feedback['previous']=result
        if not isinstance(result,dict):raise lab.Invalid('Expected a compiler recipe and a complete program')
        if compiled and (not isinstance(result.get('runtime'),dict) or not result['runtime'].get('compiler')):raise lab.Invalid('Compiled language requested. Include compiler and package names.')
        proposal=result.get('runtime',{})
        program['source']=result.get('source')
        if not isinstance(program['source'],str) or not 1<=len(program['source'])<=1800:
            raise repo.NoProduct('ยังไม่มีตัวอย่างสำหรับตรวจภาษาที่ขอ')
    if lang not in languages.NAMES:
        b=rt.bind(team,who,lang,proposal,team.brief,check_only=check)
        if b['origin'] in rt.tc.ORIGINS and 'previous' in feedback:
            feedback['previous']['runtime']={k:v for k,v in b['recipe'].items() if k not in ('link','libraries')}
        program['runtime']=b
        scope='ตัวรันเดิมใน Windows'
        if b['origin']=='developer':
            rec=team.o.windows.read(b['package'],team.guard,b['record'])
            scope='เฉพาะในออฟฟิศ' if rec.get('private') else 'ติดตั้งใน Windows'
        if b['origin']=='compiler':scope='คอมไพเลอร์ในออฟฟิศ'
        if b['origin'] in rt.tc.ORIGINS:scope='คอมไพเลอร์ Windows บนเครื่อง'
        details=[scope+' · '+b['package']+' '+b['version'],'SHA-256 '+b['sha256']]
        if b['origin']=='compiler':details.extend(p['id']+' '+p['version']+' · '+p['license'] for p in b['resources'][1:])
        if b['origin']=='developer':details.extend([rec['proof']['page'],rec['item']['license']])
    else:details=['มีตัวรันในออฟฟิศอยู่แล้ว']
    team.report(who,'ลองรับส่งข้อความและภาษาไทยด้วย '+rt.title(lang))
    if 'previous' in feedback and program.get('runtime',{}).get('origin')=='windows-sdk' and not feedback.get('sdk_examples'):
        feedback['sdk_examples']=rt.tc.sdk.stream_examples(b['sdk']['name'],lambda:team.o.windows.check(team.guard))
    challenge(program,team.o,team.guard)
    team.guard()
    msg=rt.title(lang)+' พร้อมใช้ · ตรวจภาษาไทยและค่าว่างแล้ว'
    if program.get('runtime',{}).get('origin')=='compiler':
        names=[r['id'] for r in b['resources'][1:]]
        msg='คอมไพล์และรัน '+rt.title(lang)+' ผ่าน'+(' · ไลบรารี '+', '.join(names) if names else '')
    if program.get('runtime',{}).get('origin') in rt.tc.ORIGINS:
        msg='คอมไพล์และรัน '+rt.title(lang)+' ผ่านในเครื่อง · ตรวจภาษาไทยและค่าว่างแล้ว'
        details.append(', '.join(b['recipe']['packages']+b['recipe']['libraries']))
    file=work.atomic(folder/'language.txt','\n'.join([msg,*details]))
    proof=dict(mode='verified-language',program=program,tool='install',hash=repo.filehash(file))
    team.o.set('lang-check/'+str(team.j['id'])+'/'+str(team.j['rev']),apps.digest(proof))
    work.atomic(folder/'tool-use.json',apps.encode(proof))
    return file,msg

def review(team,proof):
    saved=team.o.get('lang-check/'+str(team.j['id'])+'/'+str(team.j['rev']))
    if not saved or apps.digest(proof)!=saved:raise work.Blocked('ผลตรวจภาษามีการเปลี่ยนแปลง')
    code=proof['program']
    try:challenge(code,team.o,team.guard)
    except lab.Invalid as exc:raise work.Blocked('ตัวรันไม่ผ่านการตรวจซ้ำ') from exc
    team.guard()
    if code.get('runtime'):
        if code['runtime'].get('origin') in rt.tc.ORIGINS:team.o.set('echo/'+apps.digest(code['runtime']),code['source'])
        rt.remember(team.o,code['runtime'])
    return dict(ok=True,proof='เปิดตัวรันแยกและตรวจข้อความซ้ำครบ 3 ชุด')
