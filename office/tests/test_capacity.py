"""Scheduler scaling, manuscript assignment, verification and restart tests."""
import json,sys,tempfile,threading,unittest
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import crew,engine,brain,work,team_docs

class CapacityTests(unittest.TestCase):
    def test_estimates(self):
        self.assertEqual(crew.estimate({}),1)
        self.assertEqual(crew.estimate(dict(threads=2,ram=4,vram=0)),1)
        self.assertLess(crew.estimate(dict(threads=24,ram=8,vram=16)),10)
        self.assertLess(crew.estimate(dict(threads=24,ram=64,vram=0)),12)
        self.assertEqual(crew.estimate(dict(threads=24,ram=64,vram=16)),12)
        self.assertGreater(crew.estimate(dict(threads=64,ram=128,vram=16)),20)
        for value in [-1,'0',None,True,{},'auto']:self.assertEqual(crew.preference(value),'auto')

    def office(self,size):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with patch('model_store.machine',return_value=dict(threads=24,ram=64,vram=16)):
            office=engine.Office(Path(tmp.name),lambda *a,**k:None)
        self.addCleanup(office.db.close)
        office.available=['test']
        office.configure(dict(owner='เจ้าของ',model='test',first='คน1'))
        for i in range(2,size+1):office.hire('คน'+str(i))
        return office

    def test_selection(self):
        o=self.office(18)
        self.assertEqual(crew.capacity(o),12)
        for value,expected in [(3,3),('15',15),(30,18),('auto',12)]:
            o.configure(dict(owner='เจ้าของ',model='test',parallel=value))
            self.assertEqual(crew.capacity(o),expected)
        self.assertEqual(crew.capacity(self.office(2)),2)

    def test_selected_team_multiple_chapters_and_single_artifact(self):
        o=self.office(18)
        o.say('ทุกคน ช่วยกันเขียนคู่มือเปิดร้านดอกไม้ รวมเป็นเล่มเดียว')
        self.assertEqual(len(o.jobs()),1)
        gate=threading.Barrier(12,timeout=8)
        def answer(model,system,data,*args,**kwargs):
            if '"members"' in system:
                return dict(members=[dict(name='คน'+str(n),role='อ่านและตรวจ') for n in range(1,13)],reviewer='คน12')
            if '"offer"' in system:
                who=system.split(' ถนัด')[0].removeprefix('คุณคือ ')
                if int(who.removeprefix('คน'))<=12:gate.wait()
                return dict(offer='เสนอหัวข้อ'+who,review=True)
            if '"sections"' in system:
                if 'outline' in json.loads(data):return dict(sections=json.loads(data)['outline'])
                actors=list(json.loads(data)['roles'])
                return dict(title='ทีมดอกไม้',sections=[dict(author=actors[i%11],topic='วิธีที่ '+str(i+1)) for i in range(18)])
            if '"ok"' in system:return dict(ok=True,proof='พบเนื้อหาของบท')
            return 'เนื้อหา '+json.loads(data)['part']
        with patch.object(work,'ask',side_effect=answer):
            o.sql("UPDATE jobs SET state='run'")
            o.execute(o.job())
            j=o.job()
            self.assertEqual(j['state'],'done',j['detail'])
            saved=brain.read(o,j)
            self.assertEqual(len(saved['bids']),12)
            self.assertEqual(len({s['who'] for s in saved['steps'] if s.get('section')}),11)
            self.assertEqual(set(saved['staffing']),{'คน'+str(i) for i in range(1,13)})
            self.assertEqual(len(saved['done']),19)
            self.assertEqual(sum(x['deliver'] for x in saved['done'].values()),1)
            self.assertTrue(all(x['reviewer']!=x['who'] for x in saved['done'].values()))
            self.assertEqual((o.output/j['file']).read_text(encoding='utf8').count('เนื้อหา '),18)
            # A changed chapter invalidates the join, even when its own file was untouched.
            (o.output/saved['done']['1']['file']).write_text('changed',encoding='utf8')
            o.sql("UPDATE jobs SET state='run'")
            o.execute(o.job())
            self.assertEqual(o.job()['state'],'done')
            self.assertEqual(len(o.sql("SELECT id FROM activity WHERE phase='เขียนเอกสาร'")),19)

    def test_heading_normalization(self):
        self.assertEqual(team_docs.body('## บทที่ 2: จัดร้าน\n\n## ขั้นตอน\nทดสอบ','จัดร้าน'),'### ขั้นตอน\nทดสอบ')
        self.assertEqual(team_docs.body('**จัดร้าน**\nเนื้อหา','จัดร้าน'),'เนื้อหา')
        self.assertEqual(team_docs.body('1. ทำความสะอาด\n2. จัดร้าน','จัดร้าน'),'1. ทำความสะอาด\n2. จัดร้าน')

    def test_assignment_errors(self):
        for rows in [[],[('A','x'),('A','')],[('A','x'),('C','y')],[('A','x'),('B','x')]]:
            with self.assertRaises(ValueError):
                team_docs.allocate(dict(sections=[dict(author=a,topic=t) for a,t in rows]),['A','B'],[])
        self.assertFalse(team_docs.requested('เขียนคู่มือให้ทุกคนอ่าน'))
        self.assertFalse(team_docs.requested('ช่วยกันเขียนเอกสารแยกไฟล์'))
        self.assertFalse(team_docs.requested('ไม่ต้องแบ่งงาน เขียนคู่มือเล่มเดียว'))
