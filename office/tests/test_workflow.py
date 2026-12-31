import sys,unittest,tempfile,json,re
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine,brain,work,forge,packages,sites,internet
class Workflow(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.o=engine.Office(Path(self.tmp.name),lambda *a,**kw:None)
        self.addCleanup(self.o.db.close)
        self.o.available=['mock']
        self.o.configure(dict(owner='เจ้าของ',first='มิน',model='mock'))
        self.o.hire('บอส','ทดสอบ')
        self.o.hire('ใบชา','เขียนโปรแกรม')
        self.o.hire('พิม','เอกสาร')
        self.made=0
        mock=patch.object(work,'ask',side_effect=self.model)
        mock.start();self.addCleanup(mock.stop)
    def model(self,model,system,data,tokens,structured,*args,**kw):
        if forge.AUTHOR in system:
            self.made+=1
            return dict(name='นับเอ',source='function run(input){return String((input.match(/a/ig)||[]).length)}')
        if forge.TESTER in system:
            return dict(cases=[dict(input='abc',expected='1'),dict(input='AaAa',expected='4'),dict(input='Z',expected='0')])
        if '"offer"' in system:return dict(offer='ช่วยงานได้',available=True)
        if '"steps"' in system:
            return dict(lead='ใบชา',reviewer='บอส',steps=[dict(who='ใบชา',tool='invent',
                       task='นับจำนวนตัว a ไม่สนใจตัวพิมพ์เล็กใหญ่ในข้อความ คืนแค่ตัวเลข',needs=[],deliver=True),
                       dict(who='มิน',tool='text',task='สรุปผล',needs=[1],deliver=True)])
        if '"ok"' in system:return dict(ok=True,proof='เนื้อหาถูกต้อง')
        self.assertFalse(structured)
        results=json.loads(data)['inputs']
        return 'ผลที่ได้จากข้อมูลจริง '+' และ '.join(r[2] for r in results)
    def job(self,line):
        self.o.say(line)
        j=self.o.jobs()[0]
        self.o.sql("UPDATE jobs SET state='run' WHERE id=?",j['id'])
        self.o.execute(j)
        j=self.o.jobs()[0]
        self.assertEqual(j['state'],'done',j)
        return j,brain.read(self.o,j)['steps']
    def test_invent_then_share_no_technical_request(self):
        j,steps=self.job('ทุกคน หาจำนวนตัว a แล้วสรุปให้ที จากข้อความว่า ABCaa')
        self.assertEqual([s['tool'] for s in steps],['implement','tests','program','run_tool','text'])
        self.assertEqual(steps[4]['needs'],[4])
        self.assertEqual(steps[2]['needs'],[1,2])
        self.assertNotEqual(steps[0]['who'],steps[1]['who'])
        self.assertIn('3',(self.o.output/j['file']).read_text(encoding='utf8'))
        j,steps=self.job('ทุกคน หาจำนวนตัว a แล้วสรุปให้ที จากข้อความว่า AaaA')
        self.assertEqual([s['tool'] for s in steps],['run_tool','text'])
        self.assertEqual(self.made,1)
        self.assertIn('4',(self.o.output/j['file']).read_text(encoding='utf8'))
    def test_two_web_pages_with_distinct_local_program_inputs_then_word(self):
        line='ทุกคน อ่านเว็บ example.org และ www.python.org แล้วสร้างเครื่องมือชื่อ นับคำอังกฤษ สำหรับนับจำนวนครั้งที่พบข้อความ a ในข้อความรับเข้า โดยไม่สนใจตัวพิมพ์เล็กใหญ่ นับแบบข้อความย่อย คืนผลเฉพาะตัวเลข แล้วสรุปผลเป็นไฟล์ Word'
        def receive(net,url,*args):
            return internet.Answer(200,{'content-type':'text/html'},b'<title>Example</title><p>'+ (b'AaaAA' if 'python' in url else b'BAA')+b'</p>')
        with patch.object(internet.PublicHTTPS,'fetch',receive),patch.object(packages,'registered',return_value=None):
            j,steps=self.job(line)
        self.assertEqual([s['tool'] for s in steps],['browse','browse','implement','tests','program','run_tool','run_tool','text','word'])
        self.assertTrue(all(s['needs']==[] for s in steps[:4]))
        self.assertEqual(steps[7]['needs'],[6,7])
        self.assertEqual(steps[8]['needs'],[8])
        self.assertEqual(self.made,1)
        text=packages.word_text(self.o.output/j['file'])
        for part in ['ผลที่ตรวจแล้ว   2','ผลที่ตรวจแล้ว   5','https://example.org/','https://www.python.org/']:self.assertIn(part,text)
    def test_planner_cannot_smuggle_actions(self):
        self.o.say('ทุกคน เขียนบทความ')
        t=brain.Team(self.o,self.o.jobs()[0],self.o.output,'mock',lambda *a:None,lambda:True)
        for tool in ['install','tests','program','browse','qr','word','invent','run_tool','recheck']:
            with self.subTest(tool=tool),self.assertRaises(ValueError):
                t.normalize(dict(steps=[dict(who='มิน',tool=tool,task='test',needs=[],input='invented',deliver=True)]),['มิน'])
if __name__=='__main__':unittest.main()
