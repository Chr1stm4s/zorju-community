"""Opt-in local integration test: ten independent writing steps and peer reviews."""
import json,sys,tempfile,time
from pathlib import Path
base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base))
import brain,engine,work

names=['มิน','ใบชา','นที','ฟ้า','ข้าว','อิง','ดาว','ก้อง','ต้น','เมย์']
topics=['จัดลำดับงาน','แบ่งหน้าที่','ขอข้อมูลเพิ่ม','ส่งต่องาน','ตรวจทาน','ประชุมสั้น','บันทึกข้อตกลง','รับมือเหตุแทรก','ให้คำแนะนำ','สรุปท้ายวัน']

def main(model):
    work.check_queue(work.OLLAMA)
    assert model in work.models()
    out=base/'build'/'ten'
    out.mkdir(parents=True,exist_ok=True)
    peak=0
    def emit(event,**state):
        nonlocal peak
        if event!='state' or len(state['crew'])<=peak:return
        peak=len(state['crew'])
        print('active',peak,flush=True)
        if peak==10:
            scene={k:state[k] for k in ('people','crew','jobs','wardrobe','dressModes','roomStyle')}
            scene['prefs']={'office':'บ้านใบไม้'}
            (out/'team.json').write_text(json.dumps(scene,ensure_ascii=False),encoding='utf8')
    with tempfile.TemporaryDirectory() as directory:
        office=engine.Office(Path(directory),emit)
        office.available=[model]
        try:
            office.configure(dict(owner='ผู้ทดสอบ',first=names[0],model=model,parallel=10,office='บ้านใบไม้'))
            for name in names[1:]:office.hire(name,'เขียนคู่มือ')
            assert len(office.people())==10 and office.profile()['parallel']==10
            office.say('มิน เขียนเอกสารคู่มือทีมออฟฟิศ แต่ละคนเขียนเฉพาะหัวข้อของตัวเองเป็นคำแนะนำสั้น ๆ ภาษาไทย พร้อมประโยคตัวอย่างหนึ่งประโยค')
            job=office.jobs()[0]
            steps=[dict(who=name,task=topic+' ในทีมออฟฟิศ เขียนเฉพาะหัวข้อนี้ ไม่เกิน 4 บรรทัด',tool='text',needs=[],deliver=True)
                   for name,topic in zip(names,topics)]
            office.set(brain.slot(job),dict(steps=steps,done={},issues={},drafts={},log=[],checks=[],
                lead=names[0],reviewer=names[1],bids={n:dict(available=True) for n in names}))
            office.worker.start()
            deadline=time.monotonic()+1800
            while time.monotonic()<deadline and office.jobs()[0]['state'] in ('queue','run'):
                time.sleep(.4)
            job=office.jobs()[0]
            rows=office.sql("SELECT actor,step,phase,start,finish,outcome FROM activity ORDER BY start")
            primary={}
            for r in rows:primary.setdefault(r['actor'],r)
            overlap=(min(r['finish'] for r in primary.values())-max(r['start'] for r in primary.values()))/1e9
            print('state',job['state'],job['detail'],'peak',peak,'seconds overlapping',overlap,flush=True)
            (out/'activity.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')
            assert job['state']=='done' and peak==10 and overlap>0 and len(primary)==10
            done=office.get(brain.slot(job))['done']
            assert len(done)==10
            sections=['# คู่มือทีมออฟฟิศ']
            for i,(name,topic) in enumerate(zip(names,topics),1):
                text=(office.output/done[str(i)]['file']).read_text(encoding='utf8').strip()
                assert text
                sections.extend(['## '+name+' · '+topic,text])
            (out/'handbook.md').write_text('\n\n'.join(sections)+'\n',encoding='utf8')
            print('Verified ten files and activity log',flush=True)
        finally:
            office.stop.set()
            office.wake.set()
            if office.worker.is_alive():office.worker.join(2)
            office.roster.finish(10)
            office.db.close()

if __name__=='__main__':
    main(sys.argv[1] if len(sys.argv)>1 else 'qwen3.5:9b')
