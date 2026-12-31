"""A displayed, verified form can be submitted once by a separately delegated employee."""
import hashlib,json,time
from pathlib import Path
import evidence
from internet import WebError

def fingerprint(entries):
    return hashlib.sha256(json.dumps(entries,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def source(o,shown):
    import brain,sites
    if not shown or not 0<=time.time()-shown['stamp']<900:
        raise WebError('ขอให้เปิดดูฟอร์มอีกครั้ง ตัวอย่างที่ใช้ส่งได้มีอายุ 15 นาที')
    job=o.sql("SELECT * FROM jobs WHERE id=? AND rev=? AND state='done' AND kind='browse'",shown['job'],shown['rev'])
    if not job:raise WebError('งานฟอร์มเปลี่ยนไป ขอให้เปิดดูตัวอย่างใหม่')
    j=job[0]
    record=brain.read(o,j).get('done',{}).get(shown['step'],{})
    if record.get('tool')!='browse':raise WebError('ยังไม่มีหลักฐานจากเว็บ')
    path=evidence.verify(o,o.output/('job-%04d-v%d'%(j['id'],j['rev'])),record)
    if not path or record.get('receipts',{}).get('proof.json')!=shown['proof']:
        raise WebError('หลักฐานหรือตัวอย่างที่เคยดูเปลี่ยนไป กรุณาลองกรอกใหม่')
    info=evidence.read(path,'proof.json')
    draft=info.get('preview') or {}
    if not draft.get('digest') or info['posted'] or not draft.get('buttons') or draft['url']!=info['target']:
        raise WebError('ใช้ฟอร์มตัวอย่างที่เปิดจากหน้าตรงและยังไม่ได้ส่งเท่านั้น')
    ops=sites.actions(j['brief'])
    if not ops or any(a!='field' for a,v in ops):raise WebError('ขอให้กรอกบนหน้าฟอร์มโดยตรงก่อนส่ง')
    return draft,ops

def show(o,j):
    import brain
    o.set('shown-form',{})
    if j and j['state']=='done':
        d=brain.read(o,j)
        for k,row in d.get('done',{}).items():
            if row['tool']!='browse' or 'page.png' not in row.get('receipts',{}):continue
            folder=o.output/('job-%04d-v%d'%(j['id'],j['rev']))
            p=evidence.verify(o,folder,row)
            if not p:continue
            info=evidence.read(p,'proof.json')
            if not info.get('preview') or info.get('posted'):continue
            photo=p.with_name('page.png')
            o.preview(dict(j,file=str(photo.relative_to(o.output))))
            o.set('shown-form',dict(job=j['id'],rev=j['rev'],step=k,proof=row['receipts']['proof.json'],stamp=time.time()))
            return
    o.reply('งานนี้ยังไม่มีฟอร์มที่กรอกไว้ให้ดู',remember=False)

def submit(o):
    import sites
    shown=o.get('shown-form',{})
    try:
        draft,ops=source(o,shown)
        entry=next((s for s in o.profile().get('sites',[]) if s.get('url')==draft['url'] and s.get('who')),None)
        if not entry:raise WebError('ยังไม่ได้มอบสิทธิ์ให้ใครส่งจากหน้านี้')
        who=entry['who']
        if o.focus not in ('','ทุกคน',who):raise WebError('สิทธิ์ส่งฟอร์มหน้านี้เป็นของ '+who)
        if entry['endpoint']!=draft['endpoint'] or entry['button'] not in draft['buttons'] or bool(entry.get('session'))!=bool(draft.get('session')):
            raise WebError('บัญชีปลายทางหรือปุ่มไม่ตรงกับตัวอย่างที่ตรวจ')
        sites.pick(o,draft['url'],who,True)
        key='form-claimed/'+str(shown['job'])+'/'+str(shown['rev'])+'/'+shown['step']
        if o.get(key):raise WebError('ส่งต่อให้ผู้รับผิดชอบไปแล้ว ดูผลที่งาน '+str(o.get(key)))
        with o.intake():
            o.assign('เปิดเว็บ '+draft['url']+' แล้วกดส่ง',kind='browse',group=[who],staged=True)
            o.set('form-approval/'+str(o.last_seen),dict(shown=shown,entry=entry))
            o.set(key,o.last_seen)
            o.set('shown-form',{})
        o.reply('รับข้อมูลจากตัวอย่างแล้ว จะตรวจสิทธิ์กับปลายทางอีกครั้งก่อนส่ง',who=who,spoken=False)
    except WebError as exc:o.reply(str(exc),remember=False)

def approved(team):
    """Never reuse a draft across an edit, expired confirmation, account or target change."""
    o=team.o
    pref=o.get('form-approval/'+str(team.j['id']))
    if not pref:return None
    entry=pref['entry']
    if team.j['rev']!=1 or entry not in o.profile().get('sites',[]) or entry['who']!=team.j['staff']:
        raise WebError('ข้อมูลมอบหมายเปลี่ยน จึงยังไม่ส่ง')
    d,ops=source(o,pref['shown'])
    return ops+[('send',True)],d['digest']
