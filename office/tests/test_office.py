import json,sqlite3,tempfile,sys,time,unittest
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine,work

class OfficeTest(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root=Path(self.dir.name)
        self.events=[]
        self.open()
        self.o.configure({'owner':'ผู้ทดสอบ','talk':False})
    def open(self):
        self.o=engine.Office(self.root,lambda event,**data:self.events.append((event,data)))
        self.addCleanup(self.o.db.close)
        self.say=self.o.say
    def test_first(self):
        self.say('เขียนเนื้อหา')
        self.assertFalse(self.o.jobs())
        self.say('รับพนักงานชื่อมิน ถนัดวาดภาพ')
        self.assertEqual(self.o.people()[0]['name'],'มิน')
        self.say('สร้างพนักงานชื่อบอส เก่งเขียนเว็บ')
        self.say('ทุกคน ช่วยทำเว็บไซต์ร้านกาแฟ')
        j=self.o.job()
        self.assertEqual((j['staff'],j['kind']),('บอส','web'))
        self.say('มิน ทำหนังแมว 1 นาที')
        self.assertEqual(self.o.job()['kind'],'movie')
        self.say('เปลี่ยนให้แมวกลับบ้าน')
        self.assertEqual(self.o.job()['rev'],2)
        self.assertIn('กลับบ้าน',self.o.job()['brief'])
        self.say('มิน พักงาน')
        self.assertEqual(self.o.job()['state'],'paused')
        self.say('ทำต่อ')
        self.assertEqual(self.o.job()['state'],'queue')
    def test_record(self):
        self.o.hire('มิน')
        self.say('มิน จดว่า ประชุมบ่ายสอง')
        self.o.worker.start()
        for _ in range(40):
            if self.o.job()['state']=='done':break
            time.sleep(.03)
        self.o.stop.set();self.o.wake.set();self.o.worker.join(2)
        self.assertEqual(self.o.job()['state'],'done')
        self.say('ขอดูงาน')
        self.assertEqual(self.events[-1][1]['body'],'ประชุมบ่ายสอง')
        self.open()
        self.assertEqual(self.o.job()['state'],'done')
        self.assertEqual(self.o.people()[0]['name'],'มิน')
    def test_recovery(self):
        self.o.hire('มิน');self.say('จดว่า เรื่องแรก')
        self.o.sql("update jobs set state='run'")
        self.open()
        self.assertEqual(self.o.job()['state'],'queue')
    def test_privacy(self):
        self.o.hire('มิน');self.o.hire('บอส')
        self.say('มิน จำไว้ว่า ชอบทานส้ม เก็บไว้ระหว่างเรา')
        self.assertTrue(self.o.recall('ทานส้ม','มิน'))
        self.assertFalse(self.o.recall('ทานส้ม','บอส'))
        self.say('มิน ลืมเรื่องทานส้มไปนะ')
        self.open()
        self.o.hire('ใบชา')
        for name in ['มิน','บอส','ใบชา']:
            self.assertFalse(self.o.recall('ทานส้ม',name))
        self.o.archive()
        self.assertIn('ชอบทานส้ม',self.events[-1][1]['body'])
    def test_current_subject(self):
        self.o.hire('มิน')
        self.say('มิน จำไว้ว่า ชอบทานส้ม')
        self.say('ลืมเรื่องนี้ไปนะ')
        self.assertFalse(self.o.recall('ทานส้ม'))
    def test_routing(self):
        self.o.hire('มิน')
        self.o.until=0
        self.say('เขียนเรื่องผี')
        self.assertFalse(self.o.jobs())
        self.say('มิน โพสต์เลย')
        self.assertFalse(self.o.jobs())
        self.say('มิน')
        self.say('ดูใกล้ ๆ')
        self.assertEqual(self.events[-1][0],'camera')
        self.say('จบการสนทนา')
        self.say('จดว่า แอบบันทึก')
        self.assertFalse(self.o.jobs())
    def test_stale(self):
        self.o.hire('มิน')
        self.say('มิน เขียนตอนจบ')
        self.o.sql("UPDATE jobs SET state='run'")
        j=self.o.job()
        def late(team):
            self.say('มิน เปลี่ยนตอนจบให้กลับบ้าน')
            return work.atomic(team.dir/'old.txt','อยู่บนดวงจันทร์'),'done'
        with patch.object(engine.brain.Team,'run',late):
            self.o.execute(j)
        self.assertEqual(self.o.job()['state'],'queue')
        self.assertEqual(self.o.job()['file'],'')
    def test_lengths(self):
        self.assertEqual([work.seconds(t) for t in ['หนังหนึ่งนาที','2 นาที','20 วินาที']], [60,120,20])
    def test_film(self):
        brief='ทำหนัง 12 วินาที'
        def local(prompt,kind,target,alive):
            work.run(['ffmpeg','-loglevel','error','-nostdin','-f','lavfi','-i','color='+prompt+':s=160x90:r=24:d=5','-y',str(target)])
        with patch.object(work,'render',local),patch.object(work,'ask',return_value={'shots':['red','green','blue']}):
            out,_=work.make_media(dict(kind='movie',brief=brief),self.root,'model',lambda *a:None,lambda:True)
            work.probe(out,12)
            self.assertEqual(len(list(self.root.glob('shot*.mp4'))),3)
            with patch.object(work,'render',side_effect=AssertionError('rendered twice')):
                work.make_media(dict(kind='movie',brief=brief),self.root,'model',lambda *a:None,lambda:True)
    def test_daily(self):
        self.o.hire('มิน')
        self.say('มิน ทุกวัน 08:30 จดว่า เช็กงาน')
        self.o.daily(engine.datetime(2026,12,31,8,18))
        self.assertFalse(self.o.jobs())
        self.o.daily(engine.datetime(2026,12,31,8,31))
        self.open()
        self.o.daily(engine.datetime(2026,12,31,8,32))
        self.assertEqual(len(self.o.jobs()),1)
        self.say('มิน พักงานประจำ')
        self.o.daily(engine.datetime(2027,1,1,8,31))
        self.assertEqual(len(self.o.jobs()),1)
    def test_deletion_separate_from_forgetting(self):
        self.o.hire('มิน');self.say('จำไว้ว่า ชอบกล้วย')
        self.say('ลืมเรื่องกล้วยไปนะ')
        self.say('ลบประวัติถาวรเรื่องกล้วย')
        self.assertTrue(self.o.sql("SELECT * FROM lines WHERE body LIKE '%กล้วย%'"))
        self.say('ยืนยันลบประวัติ')
        self.assertFalse(self.o.sql("SELECT * FROM lines WHERE body LIKE '%กล้วย%'"))
    def test_paused_remains_paused(self):
        self.o.hire('มิน')
        self.say('มิน เขียนนิทาน')
        self.say('พักงาน')
        self.open()
        self.assertEqual(self.o.job()['state'],'paused')
    def test_chat(self):
        self.o.hire('มิน')
        self.say('มิน สวัสดี')
        self.o.sql("UPDATE jobs SET state='run'")
        with patch.object(work,'ask',return_value='สวัสดีผู้ทดสอบ'):
            self.o.execute(self.o.jobs()[0])
        self.assertEqual(self.o.jobs()[0]['state'],'done')
        self.assertEqual(self.events[-1][1]['text'],'สวัสดีผู้ทดสอบ')
    def test_project_sources(self):
        a,b=self.root/'shop',self.root/'studio'
        a.mkdir()
        b.mkdir()
        (a/'brief.md').write_text('ร้านกาแฟ เครื่องดื่ม',encoding='utf8')
        (b/'art.csv').write_text('โลโก้ร้านกาแฟ',encoding='utf8')
        for name,data in [('secret.txt','ร้านกาแฟ'),('notes.txt','password=ร้านกาแฟ'),('.hidden.txt','ร้านกาแฟ'),('extra.html','ร้านกาแฟ')]:
            (a/name).write_text(data,encoding='utf8')
        self.assertEqual(len(engine.projects.select(str(a),'ร้านกาแฟ')),1)
        refs=engine.projects.select(str(a)+'\n'+str(b),'สรุปร้านกาแฟ')
        self.assertEqual({k.split(' ·')[0] for k,v in refs},{'shop/brief.md','studio/art.csv'})
        self.assertFalse(engine.projects.select('','ร้านกาแฟ'))
    def test_local(self):
        with self.assertRaises(work.Blocked):work.api('https://example.org')
if __name__=='__main__':unittest.main()
