"""Deterministic tests independent of GPU and installed models."""
import unittest,time,sys,tempfile,sqlite3,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine,work,brain,workshop

class TestBrain(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.events=[]
        self.open()
        self.o.available=['mock']
        self.o.configure(dict(owner='ผู้ทดสอบ',first='มิน',model='mock',roots=str(self.root)))
        self.o.hire('บอส','วิเคราะห์ข้อมูล')
        self.o.hire('ใบชา','ตรวจงาน')
        self.o.say('ทุกคน เขียนบทความทดสอบ')
        self.plan=dict(lead='บอส',reviewer='ใบชา',checks=['บทความ'],steps=[
            dict(who='มิน',task='หาหัวข้อ',tool='outline',needs=[],deliver=False),
            dict(who='บอส',task='เขียนบทความ',tool='text',needs=[1],deliver=True)])
        self.calls=[]
        self.patch=patch.object(work,'ask',side_effect=lambda *a,**kw:self.ask(*a,**kw))
        self.patch.start()
        self.addCleanup(self.patch.stop)
    def open(self):
        self.o=engine.Office(self.root,lambda evt,**v:self.events.append((evt,v)))
        self.addCleanup(self.o.db.close)
    def runjob(self):
        j=self.o.job()
        self.o.sql("UPDATE jobs SET state='run' WHERE id=?",j['id'])
        self.o.execute(self.o.job())
        return self.o.job()
    def ask(self,model,system,data,tokens,structured,**kw):
        self.calls.append((system,data))
        if '"offer"' in system:return dict(offer='ทำงาน',available=True)
        if '"steps"' in system:return self.plan
        if '"ok"' in system:return dict(ok=True,proof='ตรวจแล้ว')
        if '"fix"' in system:return dict(fix='')
        if 'หาหัวข้อ' in data:return 'ข้อมูลต้นฉบับ'
        return 'ผลลัพธ์ผ่านการส่งต่อ'
    def test_team_handoff_and_reopen(self):
        j=self.runjob()
        self.assertEqual(j['staff'],'บอส')
        self.assertEqual(j['state'],'done')
        self.assertTrue(any('บอส' in s and 'ข้อมูลต้นฉบับ' in d for s,d in self.calls))
        self.assertTrue(any('ใบชา' in s and '"ok"' in s for s,d in self.calls))
        self.open()
        self.o.say('มิน ขอดูแผน')
        self.assertIn('ตรวจแล้ว',[v['body'] for e,v in self.events if e=='preview'][-1])
        self.assertTrue(self.o.get('team_recipes')['text'])
        self.o.say('ทุกคน ขอดูชิ้นที่ 1')
        self.assertIn('ผลลัพธ์',self.events[-1][1]['body'])
    def test_damaged_dependency(self):
        j=self.runjob()
        d=brain.read(self.o,j)
        (self.o.output/d['done']['1']['file']).write_text('changed',encoding='utf8')
        self.calls.clear()
        self.assertEqual(self.runjob()['state'],'done')
        self.assertEqual(sum('"ok"' in s for s,_ in self.calls),2)
        self.assertFalse(any('"offer"' in s for s,_ in self.calls))
    def test_loop_stops_preserves_best(self):
        orig=self.ask
        def reject(*args):
            if '"ok"' in args[1]:return dict(ok=False,issue='จำนวนไม่ถูกต้อง',fix='ลองนับใหม่',score=40)
            return orig(*args)
        self.ask=reject
        j=self.runjob()
        self.assertEqual(j['state'],'waiting')
        self.assertTrue((self.o.output/j['file']).is_file())
        self.assertLess(len(self.calls),16)
        self.open()
        self.o.say('บอส แป๊บนึง')
        self.o.say('บอส ทำต่อ')
        self.assertEqual(self.o.job()['state'],'waiting')
        self.o.say('บอส ตอบว่า ใช้จำนวนจากไฟล์ล่าสุด')
        self.assertEqual(self.o.job()['rev'],2)
        self.assertEqual(self.o.job()['state'],'queue')
    def test_independent_branch(self):
        self.plan['steps'][1]['needs']=[]
        self.plan['steps'][0]['deliver']=True
        self.plan['steps'][0]['tool']='text'
        orig=self.ask
        def branch(*args):
            if '"ok"' in args[1] and 'หาหัวข้อ' in args[2]:return dict(ok=False,issue='ไม่ทราบวันที่',fix='')
            return orig(*args)
        self.ask=branch
        j=self.runjob()
        self.assertEqual(j['state'],'waiting')
        self.assertIn('2',brain.read(self.o,j)['done'])
    def test_retry_feedback(self):
        orig=self.ask
        def retry(*args):
            if '"ok"' in args[1] and 'ข้อมูลต้นฉบับ' in args[2] and 'ฉบับใหม่' not in args[2] and 'หาหัวข้อ' in args[2]:
                return dict(ok=False,issue='ขาดวันที่',fix='ระบุวัน',score=10)
            if '"feedback":"ระบุวัน"' in args[2]:return 'ฉบับใหม่ที่มีวันที่'
            return orig(*args)
        self.ask=retry
        j=self.runjob()
        self.assertEqual(j['state'],'done')
        d=brain.read(self.o,j)
        self.assertIn('v02',d['done']['1']['file'])
        self.assertTrue(any('ฉบับใหม่' in data and 'เขียนบทความ' in data for s,data in self.calls))
    def test_incoming_urgent(self):
        orig=self.ask
        def urgent(*args):
            if 'หาหัวข้อ' in args[2] and not self.o.sql("SELECT 1 FROM jobs WHERE kind='note'"):
                self.o.say('มิน จดว่า ด่วนมาก')
            return orig(*args)
        self.ask=urgent
        self.runjob()
        self.assertEqual(self.o.sql('select state from jobs where id=1')[0]['state'],'queue')
        self.o.sql("UPDATE jobs SET state='done' WHERE kind='note'")
        self.o.last_seen=1;self.o.focus='ทุกคน'
        self.assertEqual(self.runjob()['state'],'done')
        self.assertEqual(sum('"offer"' in s for s,d in self.calls),3)
    def test_stale_plan(self):
        orig=self.ask
        def edit(*args):
            if '"steps"' in args[1]:self.o.say('ทุกคน เปลี่ยนหัวข้อเป็นผลไม้')
            return orig(*args)
        self.ask=edit
        j=self.runjob()
        self.assertEqual((j['rev'],j['state'],j['file']),(2,'queue',''))
        self.assertFalse(brain.read(self.o,j))
    def test_decline_and_solo(self):
        orig=self.ask
        def decline(*args):
            if '"offer"' in args[1]:return dict(available=False)
            return orig(*args)
        self.ask=decline
        j=self.runjob()
        self.assertEqual(j['state'],'done')
        self.assertEqual(len({x['who'] for x in brain.read(self.o,j)['done'].values()}),1)
    def test_dag(self):
        t=brain.Team(self.o,self.o.job(),self.root,'mock',None,lambda:True)
        self.plan['steps'][0]['needs']=[2]
        with self.assertRaises(ValueError):t.normalize(self.plan,['มิน'])
        self.plan['steps'][0].update(tool='shell',needs=[])
        with self.assertRaises(ValueError):t.normalize(self.plan,['มิน'])
    def test_real_formula_repair_and_reuse(self):
        (self.root/'ยอดขาย.csv').write_text('สินค้า,จำนวน,ราคา\nชา,3,20\nชา,1,20\n',encoding='utf8')
        library={}
        replies=iter(['SELECT สินค้า,SUM(จำนวน)*ราคา FROM t1 GROUP BY สินค้า','SELECT สินค้า,SUM(จำนวน*ราคา) FROM t1 GROUP BY สินค้า'])
        spec='สรุปยอดขายแยกตามสินค้า'
        out,_=workshop.table(str(self.root),spec,self.root,lambda *a:dict(sql=next(replies)),'',library)
        self.assertIn('80',out.read_text(encoding='utf8'))
        self.assertTrue(library)
        out.unlink()
        (self.root/'ยอดขาย.csv').write_text('สินค้า,จำนวน,ราคา\nชา,3,20\nชา,1,55\n',encoding='utf8')
        out,detail=workshop.table(str(self.root),spec,self.root,None,'',library)
        self.assertIn('115',out.read_text(encoding='utf8'))
        self.assertIn('ใช้สูตรของทีม',detail)
    def test_recover_invalid_plan(self):
        self.plan['steps'][0]['tool']='unknown'
        j=self.runjob()
        self.assertEqual(j['state'],'done')
        self.assertTrue(any('แผนที่เสนอ' in x for x in brain.read(self.o,j)['log']))
    def test_voice_desk_and_listen(self):
        self.o.say('มิน จัดโต๊ะให้มีหนังสือ')
        self.o.say('มิน ขอฟังบอส')
        self.assertEqual(self.o.listen,'บอส')
        self.o.say('ปิดเสียงทีม')
        self.assertFalse(self.o.listen)
        self.open()
        self.assertEqual(self.o.people()[0]['desk'],'หนังสือ')
    def test_personal_info_stays_out(self):
        self.o.say('มิน จำไว้ว่า ชอบโทนม่วง เก็บไว้ระหว่างเรา')
        self.o.say('มิน จำไว้ว่า ชอบโทนเหลือง')
        self.o.say('มิน จำไว้ว่า ชอบโทนน้ำเงิน')
        ctx=brain.preferences(self.o,self.o.job())
        self.assertNotIn('ม่วง',ctx)
        self.assertNotIn('เหลือง',ctx)
        self.assertIn('น้ำเงิน',ctx)
    def test_earlier_work_and_forget(self):
        self.runjob()
        self.o.say('บอส เขียนภาคต่อจากงานที่ 1')
        self.assertIn('ผลลัพธ์ผ่านการส่งต่อ',brain.history(self.o,self.o.job()))
        self.o.say('บอส ลืมเรื่องบทความทดสอบไปนะ')
        with self.assertRaises(work.Blocked):brain.history(self.o,self.o.job())
    def test_supplemental_note_while_waiting(self):
        self.o.sql("UPDATE jobs SET state='run'")
        self.o.quick.start()
        self.o.say('มิน จดว่า ธุระด่วน')
        for _ in range(40):
            if self.o.jobs()[0]['state']=='done':break
            time.sleep(.05)
        self.o.stop.set()
        self.o.quick.join(2)
        self.assertEqual([j['state'] for j in self.o.jobs()],['done','run'])
    def test_install_is_opt_in(self):
        import equipment
        with patch.object(equipment,'find',return_value=False),patch.object(equipment.subprocess,'run') as run:
            with self.assertRaises(work.Blocked):equipment.media(False,lambda t:None)
            run.assert_not_called()
    def test_compiler_fallback(self):
        (self.root/'ยอดขาย.csv').write_text('สินค้า,จำนวน,ราคา\nชา,3,20\nชา,1,55\n',encoding='utf8')
        library={}
        out,detail=workshop.table(str(self.root),'สรุปยอดขายแยกตามสินค้า',self.root,lambda *a:dict(sql='SELECT 1'),'',library)
        self.assertIn('115',out.read_text(encoding='utf8'))
        self.assertTrue(library)
    def test_old_schema(self):
        d=self.root/'old'
        d.mkdir()
        with sqlite3.connect(d/'office.db') as old:
            old.executescript("CREATE TABLE people(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT UNIQUE,skill TEXT,look TEXT); INSERT INTO people(name,skill,look) VALUES('มิน','อ่าน','0');")
        old.close()
        migrated=engine.Office(d,lambda *a,**kw:None)
        self.addCleanup(migrated.db.close)
        self.assertEqual((migrated.people()[0]['name'],migrated.people()[0]['desk']),('มิน',''))
    def test_revise_last_scene(self):
        prev=self.root/'v1';prev.mkdir()
        current=self.root/'v2';current.mkdir()
        (prev/'shots.json').write_text('["opening","ending"]')
        (prev/'voice.json').write_text('["A","B"]')
        work.run(['ffmpeg','-v','error','-f','lavfi','-i','color=blue:s=96x54:r=24:d=5',str(prev/'shot000.mp4')])
        shots=['new','revised'];lines=['X','Y']
        work.inherit_opening(dict(opening=prev),current,shots,lines,lambda *_:None)
        self.assertEqual(shots,['opening','revised'])
        self.assertEqual(lines,['A','Y'])
        self.assertTrue((current/'shot000.mp4').exists())
        self.assertFalse((current/'shot001.mp4').exists())
    def test_wait_for_gpu_without_owner(self):
        self.ask=lambda *a:(_ for _ in ()).throw(work.Blocked('กำลังรอคิวการ์ดจอที่พร้อมใช้งาน'))
        j=self.runjob()
        self.assertEqual(j['state'],'deferred')
        self.assertIn(j['id'],self.o.defer)
        self.open()
        self.assertEqual(self.o.job()['state'],'queue')
    def test_oversized_reply(self):
        orig=self.ask
        def long_answer(*args):
            if '"offer"' in args[1] and args[3]<500:raise work.Blocked('คำตอบยาวเกินไป ต้องแบ่งงานเป็นส่วนย่อย')
            return orig(*args)
        self.ask=long_answer
        j=self.runjob()
        self.assertEqual(j['state'],'done')
        self.assertTrue(any('คำตอบยาวเกินไป' in v for v in brain.read(self.o,j)['log']))
    def test_referee_checks_export_independently(self):
        inputs=self.root/'input'
        inputs.mkdir()
        (inputs/'ยอดขาย.csv').write_text('สินค้า,จำนวน,ราคา\nกาแฟ,3,40\nชา,2,35\nกาแฟ,1,55\n',encoding='utf8')
        self.o.configure(dict(owner='ผู้ทดสอบ',roots=str(inputs),model='mock'))
        j=self.o.job()
        j['brief']='ยอดขายแยกตามสินค้าและยอดรวม'
        out=self.root/'export.csv'
        out.write_text('สินค้า,รายได้\nกาแฟ,175\nชา,70\n',encoding='utf8')
        t=brain.Team(self.o,j,self.root,'mock',None,lambda:True)
        result=t.review(dict(tool='table'),'ใบชา',out,'')
        self.assertTrue(result['ok'])
        self.assertIn('245',result['proof'])
        self.assertFalse(self.calls)
        facts=workshop.sales_check(str(inputs),j['brief'],out)
        self.assertTrue(workshop.summary_ok(facts,'กาแฟสูงสุด ยอดรวมทั้งร้าน 245 บาท'))
        self.assertFalse(workshop.summary_ok(facts,'กาแฟสูงสุด 245 ยอดรวมทั้งร้าน 210 บาท'))
        out.write_text('สินค้า,รายได้\nกาแฟ,175\nชา,35\n',encoding='utf8')
        self.assertFalse(t.review(dict(tool='table'),'ใบชา',out,'')['ok'])
    def test_data_boundary(self):
        for statement in ["ATTACH 'data' AS x","select * from sqlite_master","SELECT randomblob(100)","SELECT 1","select * from t1;delete from t1"]:
            with self.assertRaises((sqlite3.Error,ValueError)):
                workshop.calc([(1,'x',[['x'],['1']])],statement)
        base='<html><head></head><body>TEXT</body></html>'
        self.assertTrue(workshop.static(workshop.wrap(base)))
        for x in ['<script>1</script>','<img src="https://example.org">','<iframe>', '<meta http-equiv=refresh>']:
            self.assertFalse(workshop.static(workshop.wrap(base.replace('TEXT',x))))
if __name__=='__main__':unittest.main()
