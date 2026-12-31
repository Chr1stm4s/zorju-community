"""Barrier tests require overlapping real workers, not just queued tasks."""
import sys,tempfile,threading,time,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import brain,engine,work

class CrewTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.events=[]
        self.o=engine.Office(Path(tmp.name),lambda event,**kw:self.events.append((event,kw)))
        self.addCleanup(self.o.db.close)
        self.o.available=['mock']
        self.o.configure(dict(owner='เจ้าของ',model='mock',first='มิน',parallel=3))
        self.o.hire('บอส')
        self.o.hire('ใบชา')
        self.workers=[]
        self.addCleanup(self.cleanup)
    def cleanup(self):
        self.o.stop.set();self.o.wake.set()
        if self.o.worker.is_alive():self.o.worker.join(2)
        self.o.roster.finish(4)
    def seed(self,name,steps):
        self.o.say(name+' เขียนเอกสาร')
        j=self.o.jobs()[0]
        self.o.set(brain.slot(j),dict(steps=steps,done={},issues={},drafts={},log=[],checks=[],
            lead=name,reviewer='ใบชา',bids={n:dict(available=True) for n in ['มิน','บอส','ใบชา']}))
        return j['id']
    def step(self,name,task,needs=None):
        return dict(tool='text',task=task,who=name,needs=needs or [],deliver=True)
    def start(self,produce):
        for item in (patch.object(brain.Team,'produce',produce),patch.object(brain.Team,'review',lambda *args:dict(ok=True,proof='ตรวจไฟล์แล้ว'))):
            item.start()
            self.addCleanup(item.stop)
        self.o.worker.start()
    def wait(self,fn,timeout=5):
        until=time.monotonic()+timeout
        while time.monotonic()<until:
            if fn():return
            time.sleep(.015)
        self.fail(str(self.o.jobs()))
    def test_dag_with_join(self):
        gate=threading.Barrier(2)
        self.seed('มิน',[self.step('มิน','ต้นฉบับหนึ่ง'),self.step('บอส','ต้นฉบับสอง'),self.step('ใบชา','รายงาน',[1,2])])
        def produce(t,s,folder,prompt,who,tool):
            if not s['needs']:
                gate.wait(2)
                time.sleep(.12)
            else:
                assert 'ต้นฉบับหนึ่ง' in prompt and 'ต้นฉบับสอง' in prompt
                assert len(t.d['done'])==2
            return work.atomic(folder/'output.md',s['task']),'ผ่าน'
        self.start(produce)
        self.wait(lambda:self.o.job()['state']=='done')
        rows=self.o.sql("SELECT * FROM activity WHERE phase!='ตรวจงาน' ORDER BY step")
        self.assertEqual(len(rows),3)
        self.assertLess(rows[1]['start'],rows[0]['finish'])
        self.assertLess(rows[0]['start'],rows[1]['finish'])
        self.assertGreaterEqual(rows[2]['start'],max(rows[0]['finish'],rows[1]['finish']))
        self.assertTrue(any(len(v.get('crew',[]))>=2 for e,v in self.events))
    def test_two_projects_real_overlap(self):
        wait=threading.Barrier(2)
        for name in ('มิน','บอส'):self.seed(name,[self.step(name,name+'ทำงาน')])
        def produce(t,s,folder,prompt,who,tool):
            wait.wait(2)
            time.sleep(.12)
            return work.atomic(folder/'a.md',s['task']),'ผ่าน'
        self.start(produce)
        self.wait(lambda:all(j['state']=='done' for j in self.o.jobs()))
        rows=self.o.sql("SELECT * FROM activity WHERE phase!='ตรวจงาน' ORDER BY start")
        self.assertNotEqual(rows[0]['job'],rows[1]['job'])
        self.assertLess(rows[1]['start'],rows[0]['finish'])
        self.assertNotEqual(self.o.jobs()[0]['file'],self.o.jobs()[1]['file'])
    def test_same_actor_exclusive(self):
        for _ in range(2):self.seed('มิน',[self.step('มิน','เตรียม')])
        def produce(t,s,folder,prompt,who,tool):
            time.sleep(.1)
            return work.atomic(folder/'a.md',s['task']),'ผ่าน'
        self.start(produce)
        self.wait(lambda:all(j['state']=='done' for j in self.o.jobs()))
        rows=self.o.sql("SELECT * FROM activity WHERE actor='มิน' ORDER BY start")
        self.assertEqual(len(rows),2)
        self.assertGreaterEqual(rows[1]['start'],rows[0]['finish'])
    def test_cancel_sibling_running(self):
        entered=threading.Event()
        leave=threading.Event()
        for name in ('มิน','บอส'):self.seed(name,[self.step(name,'ทดสอบ')])
        def produce(t,s,folder,prompt,who,tool):
            if who=='มิน':
                entered.set();leave.wait(3)
            return work.atomic(folder/'a.md',who),'ผ่าน'
        self.start(produce)
        self.assertTrue(entered.wait(2))
        self.o.say('มิน ยกเลิกงานที่ 1')
        leave.set()
        self.wait(lambda:not self.o.roster.running)
        jobs=self.o.jobs()
        self.assertEqual([j['state'] for j in jobs],['done','cancel'])
        self.assertFalse(jobs[1]['file'])
        self.assertFalse(self.o.roster.view())
    def test_pause_resume_rejects_old_result(self):
        entered=threading.Event();leave=threading.Event()
        self.seed('มิน',[self.step('มิน','ทดสอบ')])
        def produce(t,s,folder,prompt,who,tool):
            old=not entered.is_set()
            if old:entered.set();leave.wait(2)
            return work.atomic(folder/'a.md','old' if old else 'new'),'ผ่าน'
        self.start(produce)
        self.assertTrue(entered.wait(2))
        self.o.say('มิน พักงาน')
        self.o.say('ทำต่อ')
        leave.set()
        self.wait(lambda:self.o.job()['state']=='done')
        self.assertEqual((self.o.output/self.o.job()['file']).read_text(encoding='utf8'),'new')

if __name__=='__main__':unittest.main()
