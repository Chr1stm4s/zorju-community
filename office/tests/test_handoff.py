"""Validation of checkpoint hand-offs, fallback strategies, and durable team joins."""
import json,tempfile,time,sys,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine,brain,teams,handoff,forge,quality,work,evidence,office_flow,internet,packages,lab

class Resume(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.events=[]
        self.open();self.addCleanup(self.close)
        self.o.configure(dict(first='มิน',owner='ทดสอบ',parallel=3))
        self.o.hire('พิม','อ่านเว็บ เขียนรายงาน')
        self.o.hire('บอส','ตรวจเอกสาร')
    def open(self):
        self.o=engine.Office(self.root,lambda e,**x:self.events.append((e,x)))
    def close(self):
        self.o.stop.set();self.o.wake.set()
        if self.o.worker.is_alive():self.o.worker.join(2)
        self.o.roster.finish(3);self.o.db.close()
    def wait(self,what):
        deadline=time.time()+9
        while time.time()<deadline:
            if what():return
            time.sleep(.025)
        self.fail(self.o.jobs())
    def submit(self,text):
        self.o.say('ทุกคน '+text)
        j=self.o.jobs()[0]
        self.o.sql("UPDATE jobs SET state='run' WHERE id=?",j['id'])
        self.o.execute(j)
        j=self.o.jobs()[0]
        self.assertEqual(j['state'],'done',j)
        return j
    def team(self,j):
        folder=self.o.output/('job-%04d-v%d'%(j['id'],j['rev']))
        return brain.Team(self.o,j,folder,'mock',lambda *a,**k:None,lambda:True)
    def test_private_intermediates_and_recovery(self):
        self.o.available=['mock'];self.o.configure(dict(owner='ทดสอบ',model='mock'))
        def write(model,system,data,*args,**kwargs):
            if forge.TESTER in system:return {'cases':[dict(input=v,expected=e) for v,e in [('cafe','1'),('cafecafe','2'),('X','0')]]}
            if forge.AUTHOR in system:return dict(source='function run(input){return "0"}')
            self.fail(system)
        with patch.object(work,'ask',write):
            j=self.submit('สร้างเครื่องมือชื่อ นับคาเฟ่ สำหรับนับจำนวนครั้งที่พบข้อความ cafe ในข้อความ นับแบบข้อความย่อย ไม่สนใจตัวพิมพ์เล็กใหญ่')
        row=self.o.shelf.active('นับคาเฟ่')
        self.assertEqual(self.o.shelf.read(row)['method'],'rule-recovery')
        self.assertEqual(self.o.shelf.use('นับคาเฟ่','CAFEcafe-xcafey',lambda:None),'3')
        self.assertTrue(j['file'].endswith('tool.md'))
        self.assertFalse(any('function run' in str(v) or 'cases.json' in str(v) for e,v in self.events if e in ('preview','board','say')))
    def test_stale_run_tool_rejects_entire_dependent_branch_only(self):
        for i in [1,2]:
            code={'name':'สลับ','source':'function run(input){return input.toUpperCase()} // '+str(i),'purpose':'เปลี่ยนพิมพ์'}
            self.o.shelf.install(code,[],'มิน',dict(id=25+i,rev=1),1,lambda:None,True)
            if i==1:
                j=self.submit('ใช้เครื่องมือสลับ กับ tea')
                t=self.team(j);row=t.d['done']['1']
                self.assertTrue(t.resolve(row))
                folder=(self.o.output/row['file']).parent
                proof=folder/'receipt.json';raw=proof.read_bytes()
                proof.write_text('{}')
                self.assertIsNone(t.resolve(row))
                proof.write_bytes(raw)
                self.assertTrue(t.resolve(row))
        self.assertIsNone(t.resolve(row))
        p=work.atomic(folder/'independent.md','good')
        other=dict(file=str(p.relative_to(self.o.output)),**evidence.capture(p,'text'))
        t.d['steps']+=[dict(tool='text',needs=[1]),dict(tool='text',needs=[]),dict(tool='text',needs=[2])]
        t.d['done']['2']=other
        t.d['done']['3']=other
        t.d['drafts']['4']=other
        t.repair_cache()
        self.assertEqual(list(t.d['done']),['3'])
        self.assertFalse(t.d['drafts'])
    def test_missing_or_substituted_web_receipt(self):
        fake=internet.Answer(200,{'content-type':'text/html'},b'<title>Used</title><p>Checked</p>')
        with patch.object(internet.PublicHTTPS,'fetch',return_value=fake):
            j=self.submit('อ่านเว็บ example.org')
        team=self.team(j);item=team.d['done']['1']
        folder=(self.o.output/item['file']).parent
        dst=team.dir/'copy'
        copied=evidence.inherit(self.o,team.dir,dst,item)
        self.assertTrue((dst/'proof.json').is_file())
        self.assertTrue(team.resolve(copied))
        proof=folder/'proof.json'
        data=json.loads(proof.read_text(encoding='utf8'))
        data['url']='https://other.example/'
        proof.write_text(json.dumps(data),encoding='utf8')
        self.assertFalse(team.resolve(item))
        proof.unlink()
        team.repair_cache()
        self.assertNotIn('1',team.d['done'])
    def test_waiting_for_team_does_not_take_capacity_or_duplicate(self):
        self.o.say('ทุกคน แบ่งเป็นสองทีม ทีมแรกสร้างคิวอาร์จากข้อความว่า ชา อีกทีมสร้างไฟล์ Word จากข้อความว่า กาแฟ แล้วรวมงานทุกทีมเป็นชุดเดียว')
        self.assertEqual(len(self.o.jobs()),3)
        self.o.say('ทุกคน พักทีมแรก')
        self.o.say('ทุกคน รวมงานทุกทีม')
        self.assertEqual(len(self.o.jobs()),3)
        self.close();self.open();self.o.worker.start()
        self.wait(lambda:self.o.sql("SELECT 1 FROM jobs WHERE id=2 AND state='done'"))
        self.assertEqual(handoff.latest(self.o)['state'],'joining')
        self.assertFalse(self.o.sql('SELECT * FROM activity WHERE job=3'))
        self.o.say('ทุกคน ทำต่อทีมแรก')
        self.wait(lambda:handoff.latest(self.o)['state']=='done')
        t=handoff.latest(self.o)
        doc=self.o.output/t['file']
        self.assertIn('กาแฟ',packages.word_text(doc))
        with zipfile.ZipFile(doc) as z:self.assertIn('word/media/preview1.png',z.namelist())
        archive=doc.with_name(handoff.ARCHIVE)
        with zipfile.ZipFile(archive) as z:
            self.assertEqual(len(z.namelist()),3)
            self.assertIn('ทีม 1/01-QR.png',z.namelist())
            self.assertNotIn('code.json',str(z.namelist()))
        team_end=max(r['finish'] for r in self.o.sql('SELECT * FROM activity WHERE job<3'))
        review=self.o.sql('SELECT * FROM activity WHERE job=3 ORDER BY start')
        self.assertLessEqual(team_end,review[0]['start'])
        self.assertNotEqual(review[0]['actor'],review[1]['actor'])
        self.o.say('ทุกคน ดูงานรวม')
        self.assertTrue(any(e=='preview' and 'ผลงานจาก 2 ทีม' in v.get('body','') for e,v in self.events))
        archive.write_bytes(b'changed')
        self.o.say('ทุกคน ดูงานรวม')
        self.assertTrue(any(e=='say' and 'ไฟล์ชุดนี้เปลี่ยนไป' in v['text'] for e,v in self.events))
    def test_cancelled_member_never_produces_partial_archive(self):
        self.o.say('ทุกคน แบ่งเป็นสองทีม ทีมแรกจดว่า ชา อีกทีมจดว่า กาแฟ แล้วรวมงานเป็นไฟล์ Word')
        self.o.sql("UPDATE jobs SET state='cancel' WHERE id=2")
        handoff.refresh(self.o)
        self.assertEqual(handoff.latest(self.o)['state'],'cancel')
        self.assertFalse(list(self.o.output.rglob('*.zip')))
    def test_contract_disambiguation_and_no_operand_in_plan(self):
        prompt='เปลี่ยนเป็นตัวพิมพ์ใหญ่ ไม่ลบรายการซ้ำ ตัดช่องว่าง คงลำดับเดิม คั่นด้วยจุลภาค'
        self.assertIsNone(quality.contract(prompt))
        brief=prompt.replace('ไม่ลบ','ลบ')+' จากรายการ One,One,Two'
        self.assertEqual(office_flow.infer_inputs({'input':'One','needs':[]},brief),'One,One,Two')
        self.assertNotIn('One',office_flow.purpose('พิมพ์ One,One,Two',brief,'One,One,Two'))
        with self.assertRaises(lab.Invalid):quality.validate(quality.contract(brief),'One,One,Two','ONE,ONE')
if __name__=='__main__':unittest.main()
