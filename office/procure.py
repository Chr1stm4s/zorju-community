"""Join a staff work order to the shared portable cabinet. Decisions depend on the owner's brief."""
from __future__ import annotations
import re,json
import choose_tool,converters,work,evidence,cli_skill
from free_catalog import Unavailable,Incompatible,NoMatch,sha
import capsule

def execute(team,s,folder,who):
    box=team.o.cabinet
    brief=team.brief
    report=lambda msg:team.report(who,msg)
    ask=(lambda spec,data,limit:team.ask(who,spec,data,limit)) if team.model else None
    header=cli_skill.heading(brief)
    check_only=bool(re.search(choose_tool.CHECK,header))
    kind=converters.detect(brief) if s['tool']=='convert' else None
    if s['tool']=='convert' and not kind:raise Unavailable('ยังไม่มีวิธีตรวจผลลัพธ์ของงานแปลงนี้')
    if (kind or s.get('functional')) and choose_tool.no_install(header):check_only=True
    listing=not kind and not check_only and choose_tool.searching(header)
    args=None
    named=re.match(cli_skill.READ,header,re.I)
    retry=None
    if s.get('functional'):
        listing=False
        name,goal,_=cli_skill.task(brief)
        if name:matches=box.select('ติดตั้งโปรแกรม '+name,team.guard,report,check_only=check_only)
        else:
            terms=choose_tool.features(goal,ask)
            retry=lambda skip:box.select(goal,team.guard,report,ask,keywords=terms,check_only=check_only,exclude=skip)
            matches=retry(())
    elif kind:
        rule=converters.RECIPES[kind]
        data=converters.input_text(team.o,brief,kind)
        converters.expected(kind,data)
        # Only the task description is used in discovery. No file name or file contents.
        if named:matches=box.select('ติดตั้งโปรแกรม '+named[1],team.guard,report,check_only=check_only)
        else:
            retry=lambda skip:box.select(rule.title,team.guard,report,keywords=rule.terms,check_only=check_only,exclude=skip)
            matches=retry(())
    else:
        if listing or check_only or choose_tool.specified(header):
            matches=box.select(header,team.guard,report,ask,listing=listing,check_only=check_only)
        else:
            terms=choose_tool.features(header,ask)
            retry=lambda skip:box.select(header,team.guard,report,ask,keywords=terms,exclude=skip)
            matches=retry(())
    receipt=dict(mode='catalog' if listing else 'portable',tool=s['tool'])
    if listing:
        msg='พบโปรแกรมฟรีที่ตรงงาน '+str(len(matches))+' รายการ ยังไม่ได้ติดตั้ง'
        text=[msg]
        for i,t in enumerate(matches,1):
            text+=['',str(i)+'. '+t['name']+' '+t['version']+' · '+t['license'],t['description'],t['source'].split('/releases/')[0]]
        path=work.atomic(folder/'choices.txt','\n'.join(text))
        receipt['matches']=[x['manifest'] for x in matches]
    else:
        candidate=matches[0]
        tried=set()
        verified=None
        def preflight(path,digest):
            nonlocal verified
            report('กำลังลอง '+candidate['name']+' ด้วยข้อมูลตัวอย่างก่อนใช้ไฟล์จริง')
            def trial(args,payload,**opts):
                box.check(team.guard)
                return capsule.run(path,digest,args,payload,**opts)
            try:verified=converters.probe(kind,candidate['name'],trial)
            except Unavailable as exc:
                box.check(team.guard)
                raise Incompatible(str(exc)) from exc
        while True:
            tried.add(candidate['name'])
            try:
                if check_only:
                    item,path,digest=box.read(candidate['name'])
                    new=False
                    if kind:preflight(path,digest)
                else:
                    item,digest,new=box.prepare(candidate,who,team.j['id'],team.guard,report,preflight if kind else None)
                break
            except Incompatible as exc:
                if not retry or check_only or len(tried)>=3:raise
                box.check(team.guard)
                try:alternative=retry(tried)
                except NoMatch as problem:raise exc from problem
                report(candidate['name']+' ไม่ผ่านตัวอย่างหรือการตรวจรุ่น จะลองโปรแกรมอื่นที่ตรงงาน')
                candidate=alternative[0]
        name=item['name']
        receipt.update(app=name,version=item['version'],license=item['license'],source=item['source'],
                       commit=item['commit'],manifest=item['manifest'],download=item['checksum'],binary=digest,new=new)
        if kind:
            report('ทดสอบผ่าน กำลังใช้ '+name+' กับไฟล์จริง')
            copy_as=converters.copy_type(brief) if kind=='code-lines' else 'stream'
            def call(argv,body,copy_as=copy_as):return box.invoke(name,digest,argv,body,team.guard,copy_as=copy_as)
            args,value=converters.run(kind,name,call,data,verified)
            team.guard()
            work.atomic(folder/'original.txt',data)
            path=work.atomic(folder/rule.result,value)
            receipt.update(recipe=kind,input=sha(data.encode()),arguments=list(args))
            msg=rule.title+' ด้วย '+name+' แล้ว · ทวนกับต้นฉบับครบ'
            if kind=='csv-count':msg='นับได้ '+value.strip()+' แถว ไม่รวมหัวตาราง · ทวนกับต้นฉบับแล้ว'
        else:
            if not new:
                box.invoke(name,digest,item['probe'],b'',team.guard)
            msg=('ติดตั้งแล้ว' if new else 'เปิดใช้งานได้')+' · '+name+' '+item['version']+' · '+item['license']
            text='\n'.join([msg,'ติดตั้งเฉพาะในออฟฟิศของบัญชี Windows นี้','ใช้ในพื้นที่แยกโดยไม่มีสิทธิ์เครือข่าย',
                     'ตรวจเลขรุ่นและไฟล์แล้วโดย '+who,'แหล่งที่มา',item['source'],'SHA-256 ของไฟล์ดาวน์โหลด',item['checksum'],
                     'พูดว่า “หยุดใช้โปรแกรม '+name+'” เพื่อหยุดใช้ทุกทีม'])
            path=work.atomic(folder/'program.txt',text)
    team.guard()
    work.atomic(folder/'tool-use.json',json.dumps(dict(receipt,hash=evidence.digest(path)),ensure_ascii=False))
    return path,msg

def check(team,s,path,proof):
    if proof.get('mode')=='catalog':
        if not proof.get('matches') or s['tool']!='install':raise Unavailable('ไม่พบรายการโปรแกรมที่ยืนยันได้')
        return dict(ok=True,proof='ค้นชื่อและรุ่นจากคลังแล้ว ยังไม่มีการติดตั้ง')
    box=team.o.cabinet
    item,_,digest=box.read(proof['app'],proof['binary'])
    if any(item[k]!=proof[k] for k in ('source','manifest','license','version','commit')) or item['checksum']!=proof['download']:
        raise Unavailable('หลักฐานที่มาของเครื่องมือไม่ตรงกับรุ่นที่ใช้')
    if s['tool']=='utility':return cli_skill.review(team,path,proof)
    if s['tool']=='convert':
        kind=proof['recipe']
        raw=evidence.companion(path,'original.txt').read_bytes()
        if sha(raw)!=proof['input'] or kind!=converters.detect(team.brief):raise Unavailable('ข้อมูลตั้งต้นเปลี่ยนไป ขอทวนงานใหม่')
        data=raw.decode('utf8')
        if data!=converters.input_text(team.o,team.brief,kind):raise Unavailable('ต้นฉบับเปลี่ยนระหว่างตรวจ')
        if kind=='code-lines':
            args=('--format','json','--no-config')
            counted=box.invoke(item['name'],digest,args,raw,team.guard,copy_as=converters.copy_type(team.brief))
            if path.read_text(encoding='utf8')!=converters.count_result(data,counted):raise Unavailable('ผลนับบรรทัดเปลี่ยนไประหว่างตรวจ')
        else:converters.verify(kind,data,path.read_bytes())
        box.counted(team.j['id'],team.j['rev'],path.name,item['name'],digest,team.guard)
        return dict(ok=True,proof='คนตรวจอ่านไฟล์แยกแล้วเทียบข้อมูลกับต้นฉบับครบ')
    return dict(ok=True,proof='ตรวจผู้พัฒนา รุ่น และรหัสไฟล์หลังติดตั้งแล้ว')
