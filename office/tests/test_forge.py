import json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine,lab,forge,work,quality

class LabTests(unittest.TestCase):
    def test_no_host_bindings(self):
        self.assertEqual(lab.run('function run(input){return [typeof std,typeof os,typeof require,typeof fetch,typeof process,typeof Python,typeof WebSocket,input]}',
                                 ['ทดสอบ 🐒']),[['undefined']*7+['ทดสอบ 🐒']])
    def test_timeout_and_isolation(self):
        with self.assertRaises(lab.Invalid):lab.run('function run(x){for(;;){}}',['x'])
        with self.assertRaises(lab.Invalid):lab.run('function run(x){return "a".repeat(1e9)}',['x'])
        self.assertEqual(lab.run('function run(x){globalThis.a=(globalThis.a||0)+1; return a}',[1,1]),[1,1])
    def test_bad_values(self):
        for code in ["return Infinity","return NaN","return new Promise(()=>{})","return void 0","throw new Error('bad')"]:
            with self.assertRaises(lab.Invalid):lab.run('function run(x){'+code+'}',['q'])
        with self.assertRaises(lab.Invalid):lab.run('function run(i){return i}', ['q'*1100000])
        with self.assertRaises(lab.Invalid):forge.specimens('x',lambda *a:{'cases':[{'input':'a','expected':'a'}]*4})
    def test_unchanged_expectations(self):
        with self.assertRaises(lab.Invalid):forge.check('function run(input){return input}',[dict(input='x',expected='X')])
        self.assertEqual(forge.given('เขียนโปรแกรมชื่อ จัดคำ สำหรับจัดคำ'),'จัดคำ')

class ShelfTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)
        self.events=[]
        self.start()
        self.addCleanup(lambda:self.o.db.close())
        self.o.available=['mock']
        self.o.configure(dict(owner='ผู้ทดสอบ',first='มิน',model='mock',roots=str(self.path/'files')))
        self.o.hire('บอส','ตรวจ')
        self.o.hire('ทราย')
        self.count=0
        self.mock=patch.object(work,'ask',self.ask)
        self.mock.start();self.addCleanup(self.mock.stop)
    def start(self):
        self.o=engine.Office(self.path,lambda event,**kw:self.events.append((event,kw)))
    def ask(self,model,spec,data,*args,**kw):
        if quality.JUDGE in spec:return dict(expected=json.loads(data)['input'].upper(),certain=True)
        if forge.TESTER in spec:
            self.assertNotIn('source',data)
            return dict(cases=[dict(input=x,expected=x.upper()) for x in ['hello','a','A','']])
        if forge.AUTHOR in spec:
            self.count+=1
            self.assertNotIn('"cases"',data)
            if self.count==1:return dict(source='function run(x){return x}')
            if self.count==2:self.assertIn('expected',json.loads(data)['error'])
            return dict(name='เปลี่ยน',purpose='พิมพ์ใหญ่',source='function run(x){ return x.toUpperCase(); } // '+str(self.count))
        self.fail('Unexpected model call '+spec)
    def job(self,line,state='done'):
        before=len(self.o.jobs())
        self.o.say(line)
        self.assertGreater(len(self.o.jobs()),before)
        j=self.o.jobs()[0]
        self.o.sql("UPDATE jobs SET state='run' WHERE id=?",j['id'])
        self.o.execute(j)
        j=self.o.jobs()[0]
        self.assertEqual(j['state'],state,j)
        return (self.o.output/j['file']).read_text(encoding='utf8') if j['file'] else None
    def create(self):
        result=self.job('มิน เขียนโปรแกรมชื่อ ตัวใหญ่ สำหรับพิมพ์ใหญ่ ทดลองกับ rice')
        self.assertIn('RICE',result)
        self.assertIn('แก้โปรแกรม 1 ครั้ง',result)
        self.assertEqual(self.count,2)
    def test_repair_install_restart_and_file(self):
        self.create()
        self.o.db.close();self.start()
        self.assertEqual(self.job('ทราย ใช้เครื่องมือตัวใหญ่ กับ xY'), 'XY')
        folder=self.path/'files';folder.mkdir()
        (folder/'demo.txt').write_text('Hello\nTesting',encoding='utf8')
        self.assertEqual(self.job('บอส ใช้เครื่องมือตัวใหญ่ จากไฟล์ demo.txt'),'HELLO\nTESTING')
        self.assertEqual(self.o.shelf.catalog()[0]['uses'],3)
        self.o.say('บอส ขอดูเครื่องมือ')
        self.assertTrue(any(k=='preview' and 'ตัวใหญ่' in v['body'] for k,v in self.events))
    def test_recall_by_name_and_review(self):
        self.create()
        self.assertEqual(self.job('มิน ช่วยตัวใหญ่ให้ที จากรายการ ab, cd'),'AB, CD')
        self.o.say('บอส ขอดูผลทดสอบเครื่องมือตัวใหญ่')
        self.assertTrue(any(e=='preview' and 'hello  →  HELLO' in v.get('body','') for e,v in self.events))
        self.o.say('บอส ดูโค้ดเครื่องมือตัวใหญ่')
        self.assertTrue(any(e=='preview' and 'function run' in v.get('body','') for e,v in self.events))
    def test_integrity_rollback_disable(self):
        self.create()
        self.job('มิน อัปเดตเครื่องมือชื่อ ตัวใหญ่ สำหรับพิมพ์ใหญ่')
        row=self.o.shelf.active('ตัวใหญ่')
        self.assertEqual(row['version'],2)
        path=self.o.shelf.folder(row)
        (path/'source.js.txt').write_bytes(b'bad')
        self.job('บอส ใช้เครื่องมือตัวใหญ่ กับ abc','blocked')
        self.o.say('บอส ย้อนรุ่นเครื่องมือตัวใหญ่')
        self.assertEqual(self.o.shelf.active('ตัวใหญ่')['version'],1)
        self.assertEqual(self.job('บอส ใช้เครื่องมือตัวใหญ่ กับ xY'), 'XY')
        self.o.say('บอส หยุดใช้เครื่องมือตัวใหญ่')
        self.assertEqual(self.o.shelf.catalog(),[])
    def test_cross_job_withdraw_and_recheck(self):
        self.create()
        source='function run(input){return input.toUpperCase().replaceAll("8","6")}'
        def wrong(model,spec,data,*args,**kwargs):
            if forge.AUTHOR in spec:return dict(name='ตัวใหญ่',source=source)
            return self.ask(model,spec,data,*args,**kwargs)
        with patch.object(work,'ask',wrong):
            self.job('มิน อัปเดตเครื่องมือชื่อ ตัวใหญ่ สำหรับพิมพ์ใหญ่')
        folder=self.path/'files';folder.mkdir()
        (folder/'price.txt').write_bytes(b'price 88')
        self.assertEqual(self.job('ทราย ใช้เครื่องมือตัวใหญ่ จากไฟล์ price.txt'),'PRICE 66')
        old=self.o.output/self.o.jobs()[0]['file']
        self.assertEqual(self.job('บอส ใช้เครื่องมือตัวใหญ่ กับ shop 8'),'SHOP 6')
        (folder/'price.txt').write_bytes(b'price 1')
        self.o.say('บอส ย้อนรุ่นเครื่องมือตัวใหญ่')
        self.o.say('มิน ดูงานที่ใช้เครื่องมือตัวใหญ่')
        self.assertTrue(any('งาน 3 ฉบับ 1' in v.get('body','') for e,v in self.events if e=='preview'))
        doc=self.job('บอส ทวนผลเครื่องมือตัวใหญ่')
        self.assertIn('งาน 3 ฉบับ 1 ขั้น 1 · ผลต่างกัน',doc)
        changes=(self.o.output/self.o.jobs()[0]['file']).parent
        self.assertEqual((changes/'revised-3-1-1.txt').read_text(encoding='utf8'),'PRICE 88')
        self.assertEqual((changes/'revised-4-1-1.txt').read_text(encoding='utf8'),'SHOP 8')
        self.assertEqual(old.read_bytes(),b'PRICE 66')
    def test_bad_repair_never_installs(self):
        old=self.ask
        def broken(model,spec,*args,**kwargs):
            if forge.AUTHOR in spec:return dict(name='ผิด',source="function run(x){return ''}")
            return old(model,spec,*args,**kwargs)
        with patch.object(work,'ask',broken):
            self.job('มิน เขียนโปรแกรมชื่อ ผิด สำหรับทำตัวใหญ่','waiting')
        self.assertEqual(self.o.shelf.catalog(),[])

if __name__=='__main__':unittest.main()
