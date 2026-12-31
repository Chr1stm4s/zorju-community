import sys,tempfile,unittest,threading,time
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine,teams,brain,work,sites,internet
class Groups(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.events=[]
        self.open();self.addCleanup(self.stop)
        self.o.configure(dict(owner='เจ้าของ',first='มิน',parallel=4))
        self.o.hire('พิม','เว็บ');self.o.hire('บอส','วาดภาพ');self.o.hire('ใบชา','วิเคราะห์ตาราง')
    def open(self):self.o=engine.Office(self.root,lambda e,**kw:self.events.append((e,kw)))
    def stop(self):
        self.o.stop.set();self.o.wake.set()
        if self.o.worker.is_alive():self.o.worker.join(2)
        self.o.roster.finish(3);self.o.db.close()
    def submit(self):
        self.o.say('ทุกคน แบ่งเป็นสองทีม ทีมแรก อ่านเว็บ example.org ส่วนอีกทีม สร้างคิวอาร์จากข้อความว่า ร้านกาแฟ')
        return self.o.get('company/'+self.o.get('latest_company',''))
    def wait(self,predicate):
        limit=time.time()+8
        while time.time()<limit:
            if predicate():return
            time.sleep(.04)
        self.fail(self.o.jobs())
    def test_scope_restart_durable(self):
        rows=self.submit()
        self.assertEqual(len(rows),2)
        self.assertEqual([r['people'][0] for r in rows],['พิม','บอส'])
        self.assertFalse(set(rows[0]['people'])&set(rows[1]['people']))
        self.o.say('ทุกคน พักทีมแรก')
        self.stop();self.open();self.o.worker.start()
        self.wait(lambda:self.o.jobs()[0]['state']=='done')
        self.assertEqual(self.o.jobs()[1]['state'],'paused')
        with patch.object(internet.PublicHTTPS,'fetch',return_value=internet.Answer(200,{'content-type':'text/html'},b'<title>Used</title><p>Checked</p>')):
            self.o.say('ทุกคน ทำต่อทีมแรก')
            self.wait(lambda:all(x['state']=='done' for x in self.o.jobs()))
        for x in self.o.sql('SELECT * FROM activity'):
            self.assertIn(x['actor'],rows[x['job']-1]['people'])
        self.o.say('ทุกคน ดูทุกทีม')
        self.assertTrue(any(e=='preview' and 'ทีม 2' in v['body'] for e,v in self.events))
        self.o.say('ทุกคน ดูงานทีมสอง')
        self.assertTrue(any(e=='preview' and v['kind']=='image' for e,v in self.events))
    def test_do_not_starve_invention(self):
        self.o.sql("UPDATE people SET skill='ตรวจข้อมูลและคำนวณ' WHERE name='บอส'")
        parts=['จัดรูปแบบข้อความแต่ละรายการคั่นด้วยจุลภาค จากรายการ a,b,c','ดึงตารางจากเว็บ example.org ทำไฟล์ Excel']
        members=teams.allocate(self.o,parts)
        self.assertEqual([len(g) for g in members],[2,2])
        self.assertFalse(set(members[0])&set(members[1]))
    def test_voice_group_variants(self):
        for text in ['แบ่งทีม ทีมแรกทำเอกสาร อีกทีมวาดภาพ','แบ่งเป็นสองทีม ทีมหนึ่งทำรายงาน ส่วนทีมที่สองวาดภาพ','ทำสองงานพร้อมกัน งานแรกเขียนเรื่อง แล้วงานที่สองอ่านเว็บ']:
            self.assertEqual(len(teams.split(text)),2,text)
        self.assertFalse(teams.split('เขียนบทความเรื่องพนักงานสองทีม'))
        self.assertFalse(teams.split('จดว่า ทีมแรกเขียน อีกทีมตรวจ'))
        self.assertFalse(teams.split('ขอดูงานที่สอง'))
    def test_named_team_pause_does_not_interrupt_other(self):
        self.submit()
        self.o.say('ทุกคน พักทุกทีม')
        self.assertTrue(all(x['state']=='paused' for x in self.o.jobs()))
        self.o.say('ทุกคน ทำต่อทีมที่สอง')
        self.assertEqual([x['state'] for x in self.o.jobs()],['queue','paused'])
    def test_read_only_deeper_link(self):
        self.o.available=['mock'];self.o.configure(dict(owner='ทดสอบ',model='mock'))
        req=[]
        def fetch(net,url,*a):
            req.append(url)
            page=(b'<p>index</p><a href="https://different.org/">redirect</a><a href="/buy">checkout</a><a href="/product">product</a>' if url.endswith('/') else b'<p>Detail here</p>')
            return internet.Answer(200,{'content-type':'text/html'},page)
        def answer(model,system,data,*a):
            if '"pages"' in system:return dict(pages=[1,1,800])
            if '"ok"' in system:return dict(ok=True,proof='checked')
            return 'ข้อมูลสินค้า'
        with patch.object(internet.PublicHTTPS,'fetch',fetch),patch.object(work,'ask',answer):
            self.o.say('ทุกคน ช่วยหาข้อมูลสินค้าในเว็บ example.org')
            self.o.worker.start()
            self.wait(lambda:self.o.jobs()[0]['state']=='done')
        self.assertEqual(req,['https://example.org/','https://example.org/product'])
        self.assertIn('https://example.org/product',(self.o.output/self.o.jobs()[0]['file']).read_text(encoding='utf8'))
    def test_no_team_numbers_or_split_instruction(self):
        profile=dict(sites=[dict(name='ตัวอย่าง',url='https://example.org/'),dict(name='ไพทอน',url='https://www.python.org/')])
        self.o.configure(dict(owner='เจ้าของ',**profile))
        self.o.say('ทุกคน อยากได้ภาพหน้าเว็บตัวอย่าง กับคิวอาร์โค้ดจากข้อความว่า ร้านกาแฟ แล้วรวมเป็นชุดเดียว')
        one,two,final=reversed(self.o.jobs())
        self.assertEqual([one['kind'],two['kind'],final['kind']],['browse','qr','bundle'])
        self.assertEqual(two['brief'],'สร้างคิวอาร์โค้ดจากข้อความว่า ร้านกาแฟ')
        self.assertEqual(one['staff'],'พิม')
        self.assertEqual(two['staff'],'บอส')
        self.assertEqual(final['state'],'joining')
        self.assertEqual(len(self.o.get('company/'+self.o.get('latest_company'))),2)
        parts=teams.independent('อ่านเว็บตัวอย่าง พร้อมกับอ่านเว็บไพทอน แล้วก็สร้างคิวอาร์จากข้อความว่า เปิดร้าน',profile)
        self.assertEqual(parts,['อ่านเว็บตัวอย่าง','อ่านเว็บไพทอน','สร้างคิวอาร์จากข้อความว่า เปิดร้าน'])

    def test_composition_stays_together(self):
        profile=dict(sites=[dict(name='ตัวอย่าง',url='https://example.org/'),dict(name='ไพทอน',url='https://www.python.org/')])
        for text in ['ดึงตารางจากเว็บตัวอย่าง แล้วก็ทำไฟล์ Excel จากตารางนี้',
                     'อ่านเว็บตัวอย่างแล้วก็สร้างคิวอาร์จากลิงก์นี้','อ่านเว็บตัวอย่าง และทำไฟล์ Word จากหน้านี้',
                     'อ่านเว็บตัวอย่างและอ่านเว็บไพทอน แล้วเทียบกัน',
                     'อ่านเว็บตัวอย่างและสร้างเครื่องมือชื่อ นับคำ สำหรับนับในหน้านี้ แล้วทำไฟล์ Word',
                     'อ่านเว็บตัวอย่าง และใช้เครื่องมือนับคำกับข้อมูลที่ได้',
                     'อ่านเว็บตัวอย่าง แล้วก็ทำไฟล์ Excel',
                     'แก้ไขการอ่านเว็บตัวอย่าง แล้วก็เปิดเว็บไพทอน']:
            self.assertFalse(teams.independent(text,profile),text)
        parts=teams.independent('ดึงตารางจากเว็บไพทอนแล้วก็ทำไฟล์ Excel พร้อมกับสร้างคิวอาร์จากข้อความว่า สวัสดี',profile)
        self.assertEqual(parts,['ดึงตารางจากเว็บไพทอนแล้วก็ทำไฟล์ Excel','สร้างคิวอาร์จากข้อความว่า สวัสดี'])

    def test_no_new_actions_from_content(self):
        profile=dict(sites=[dict(name='ตัวอย่าง',url='https://example.org/'),dict(name='ไพทอน',url='https://www.python.org/')])
        for text in ['ทำไฟล์ Word จากข้อความว่า อ่านเว็บตัวอย่างและเปิดเว็บไพทอน',
                     'สร้างคิวอาร์จากข้อความว่า ลองไปหน้านี้ แล้วก็อ่านเว็บไพทอน',
                     'ทำไฟล์ Word จากข้อความว่า “อ่านเว็บตัวอย่างพร้อมกับเปิดเว็บไพทอน”',
                     'ทำไฟล์ Word จากข้อความว่า “อยากให้ลอง แล้วก็ทำคิวอาร์จากข้อความว่า ลงทะเบียน',
                     'จดว่า อ่านเว็บตัวอย่าง แล้วก็สร้างคิวอาร์จากข้อความว่า ขอบคุณ',
                     'เปิดเว็บไพทอนกรอกช่องหัวข้อว่า ข่าว แล้วก็กดส่ง พร้อมกับอ่านเว็บตัวอย่าง',
                     'เปิดเว็บตัวอย่างพร้อมกับติดตั้งโปรแกรมเจคิว',
                     'อ่านเว็บไพทอน และไม่ต้องเปิดเว็บตัวอย่าง',
                     'เปิดเว็บไพทอน เพื่อค้นหาคำว่า งาน และอ่านเว็บตัวอย่าง',
                     'ทุกวัน เวลา 08.00 อ่านเว็บตัวอย่าง แล้วก็อ่านเว็บไพทอน']:
            self.assertFalse(teams.independent(text,profile),text)

    def test_implicit_multi_goal_resume_and_delivery(self):
        import packages,zipfile,handoff
        self.o.say('ทุกคน ทำไฟล์เวิร์ดจากข้อความว่า ประชุมวันพรุ่งนี้ พร้อมกับสร้างคิวอาร์โค้ดจากข้อความว่า ร้านกาแฟ แล้วรวมเป็นชุดเดียว')
        self.assertEqual(len(self.o.jobs()),3)
        self.stop();self.open();self.o.worker.start()
        self.wait(lambda:all(j['state']=='done' for j in self.o.jobs()))
        word,qr,join=reversed(self.o.jobs())
        self.assertEqual(packages.word_text(self.o.output/word['file']),'ประชุมวันพรุ่งนี้')
        self.assertEqual(packages.qr_text(qr['brief']),'ร้านกาแฟ')
        with zipfile.ZipFile((self.o.output/join['file']).with_name(handoff.ARCHIVE)) as z:
            self.assertEqual(len(z.namelist()),3)
            self.assertIsNone(z.testzip())
            self.assertTrue(any(x.endswith('.png') for x in z.namelist()))
        self.assertEqual({j['kind'] for j in self.o.jobs()},{'word','qr','bundle'})

    def test_no_technical_order_for_invention(self):
        goal='จัดรูปแบบรหัสพัสดุให้ที คั่นด้วยจุลภาค ลบขีดกลางแล้วเก็บเฉพาะสี่ตัวท้ายของแต่ละรหัส จากรายการ AB-123,XY,100-1234'
        web='ดึงตารางจากเว็บ https://www.iana.org/assignments/http-status-codes/http-status-codes.xhtml แล้วทำไฟล์ Excel'
        self.o.say('ทุกคน ช่วย'+goal+' พร้อมกับ'+web+' แล้วรวมเป็นชุดเดียว')
        a,b,c=reversed(self.o.jobs())
        self.assertEqual([a['kind'],b['kind'],c['kind']],['text','browse','bundle'])
        self.assertEqual([a['brief'],b['brief']],[goal,web])
        self.assertNotIn('1234',b['brief'])
        self.assertNotIn('iana',a['brief'])
    def test_no_partial_team_publications_on_failure(self):
        import handoff
        self.o.say('ทุกคน จดว่า งานเดิม')
        original=self.o.last_seen
        self.events.clear()
        with patch.object(handoff,'reserve',side_effect=RuntimeError('simulated fault')),self.assertRaises(RuntimeError):
            self.o.say('ทุกคน อ่านเว็บ example.org พร้อมกับสร้างคิวอาร์จากข้อความว่า ชา แล้วรวมเป็นชุดเดียว')
        self.assertIsNone(self.o.get('latest_company'))
        self.assertEqual(len(self.o.jobs()),1)
        self.assertEqual(self.o.last_seen,original)
        self.assertFalse(any(kw.get('jobs') and len(kw['jobs'])>1 for e,kw in self.events))
        self.assertFalse(self.o.db.in_transaction)
        self.o.say('ทุกคน อ่านเว็บ example.org พร้อมกับสร้างคิวอาร์จากข้อความว่า ชา แล้วรวมเป็นชุดเดียว')
        self.assertEqual(len(self.o.jobs()),4)
        self.assertEqual({len(kw['jobs']) for e,kw in self.events if e=='state'},{1,4})

    def test_hard_exit_during_multijob_intake(self):
        import subprocess
        self.stop()
        try:
            child="""import engine,handoff,sys,os
from pathlib import Path
o=engine.Office(Path(sys.argv[1]),lambda *a,**k:None)
handoff.reserve=lambda *a,**k:os._exit(19)
o.say('ทุกคน จับภาพหน้าเว็บ example.org พร้อมกับสร้างคิวอาร์จากข้อความว่า ชา แล้วรวมเป็นชุดเดียว')
"""
            done=subprocess.run([sys.executable,'-X','utf8','-c',child,str(self.root)],
                                cwd=Path(engine.__file__).parent,timeout=12,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            self.assertEqual(done.returncode,19)
        finally:self.open()
        self.assertEqual(len(self.o.people()),4)
        self.assertEqual(self.o.jobs(),[])
        self.assertIsNone(self.o.get('latest_company'))
        self.assertEqual(self.o.sql('PRAGMA integrity_check'),[{'integrity_check':'ok'}])

    def test_payload_in_document_is_not_a_target(self):
        import packages
        self.o.say('ทุกคน ทำไฟล์ Word จากข้อความว่า “เปิดเว็บ example.org แล้วก็สร้างคิวอาร์จากข้อความว่า ชา”')
        self.assertEqual([j['kind'] for j in self.o.jobs()],['word'])
        self.o.worker.start()
        self.wait(lambda:self.o.jobs()[0]['state']=='done')
        self.assertEqual(packages.word_text(self.o.output/self.o.jobs()[0]['file']),'เปิดเว็บ example.org แล้วก็สร้างคิวอาร์จากข้อความว่า ชา')
        self.assertFalse(self.o.sql("SELECT 1 FROM activity WHERE phase='เปิดเว็บ'"))

    def test_spoken_join_variants(self):
        for suffix in (' แล้ว รวมเป็นชุดเดียว','แล้วรวมเป็นชุดเดี่ยว','แล้วรวมเป็นไฟล์เดียว','แล้วรวมงานทุกทีมเป็นชุดเดี่ยว'):
            self.o.say('ทุกคน ทำไฟล์เวิร์ด จากข้อความว่า วันจันทร์ พร้อมกับ สร้างคิวอาร์โค้ด จากข้อความว่า กาแฟ'+suffix)
            self.assertEqual([j['kind'] for j in self.o.jobs()[:3]],['bundle','qr','word'],suffix)
            self.assertTrue(self.o.jobs()[1]['brief'].endswith('กาแฟ'))
if __name__=='__main__':unittest.main()
