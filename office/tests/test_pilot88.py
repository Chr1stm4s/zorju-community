import sys,unittest,types
from pathlib import Path
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import desktop_pilot as p,desktop_actions as ui,packages,work,pilot_catalog

class Tests(unittest.TestCase):
    def setUp(self):
        self.team=t=Mock()
        t.brief='มองทั้งจอ เปิดกระดาษจดเปล่าไว้ แล้วคำนวณ 25 คูณ 4 กลับไปจดผล'
        t.j=dict(id=3,rev=1,kind='desktop')
        t.o.get.return_value=None
        t.o.windows.status.return_value=[]
        t.o.profile.return_value={}
        t.model='local'
    def test_goal_no_named_app(self):
        for goal in ['มองทั้งจอ คำนวณ 25 คูณ 4','ช่วยมองหน้าจอทั้งหมดแล้วจดผล','เลือกโปรแกรมเอง พิมพ์ว่า "Tea"','ทำงานบนหน้าจอ ตรวจตัวเลข']:
            self.assertEqual(packages.classify(goal),'desktop')
        for goal in ['บันทึกว่า มองทั้งจอ','อย่ามองทั้งจอ','ทำเอกสารจากข้อความว่า มองทั้งจอ','เปิดโปรแกรมที่เปิดอยู่ชื่อ Board แล้วมองทั้งจอ']:
            self.assertFalse(p.requested(goal))
    def test_disabled_prevents_screenshot(self):
        for permission in ['window_vision','desktop_input','desktop_control']:
            self.team.o.profile.return_value={permission:False}
            with patch.object(p,'Display',side_effect=AssertionError()),self.assertRaises(work.Blocked):p.run(self.team,'มิน')
    def test_no_scheduled_or_repeated_jobs(self):
        self.team.o.get.return_value=True
        with patch.object(p,'Display',side_effect=AssertionError()),self.assertRaises(work.Blocked):p.run(self.team,'มิน')
    def test_finish_only_verified_numeric_handoff(self):
        facts=dict(expression='35*3',result='105',draft='105')
        goal='คำนวณ 35 คูณ 3 แล้วกลับไปจดเฉพาะตัวเลขผลลัพธ์ลงในร่างเดิม'
        self.assertTrue(p.verified_numeric_note(goal,facts,'DraftPad'))
        self.assertFalse(p.verified_numeric_note(goal+' แล้วเปิดอีกแอป',facts,'DraftPad'))
        self.assertFalse(p.verified_numeric_note(goal,dict(facts,draft='35'),'DraftPad'))
        self.assertFalse(p.verified_numeric_note(goal,dict(facts,expression='35+3'),'DraftPad'))
        with self.assertRaises(work.Blocked):p.authorized_text('SumPad','35+3',goal,None)
    def test_goal_danger(self):
        for text in ['ชำระเงิน','ส่งรหัสผ่าน','เปิด terminal','ลบไฟล์','สั่ง powershell','ติดตั้งแอป']:
            self.team.brief='มองทั้งจอ '+text
            with patch.object(p,'Display',side_effect=AssertionError()),self.assertRaises(work.Blocked):p.run(self.team,'มิน')
    def test_untrusted_content(self):
        for x in ['abc','99*123','25+4;cmd','25/4/4','25+4.exe']:
            with self.assertRaises(work.Blocked):p.authorized_text('SumPad',x,self.team.brief,'')
        self.assertEqual(p.authorized_text('SumPad','25 × 4',self.team.brief,''),'25*4')
        with self.assertRaises(work.Blocked):p.authorized_text('DraftPad','101',self.team.brief,'100')
        with self.assertRaises(work.Blocked):p.authorized_text('EXCEL','100',self.team.brief,'100')
        self.assertEqual(p.authorized_text('DraftPad','100',self.team.brief,'100'),'100')
    def test_undeclared_app(self):
        self.team.ask.return_value={'action':'open','app':'C:/temp/calc.exe'}
        d=Mock();d.overview.return_value={}
        with patch.object(p,'Display',return_value=d),patch.object(p.vision,'snapshot'),patch.object(p,'launch') as start,self.assertRaises(work.Blocked):p.run(self.team,'มิน')
        start.assert_not_called()
    def test_replan_and_reuse(self):
        t=self.team
        t.ask.side_effect=[dict(action='open',app='DraftPad'),dict(action='type',app='DraftPad',text='25*4'),
            dict(action='type',app='SumPad',text='25*4'),dict(action='tap',label='Calculate',x=500,y=700),
            dict(action='type',app='DraftPad',text='100'),dict(done=True,evidence='100')]
        d=Mock()
        d.overview.return_value={}
        d.observe.side_effect=[dict(token=str(i),w=500,height=300) for i in (1,2,3,4,5,6,6)]
        with patch.object(p,'Display',return_value=d),patch.object(p.vision,'snapshot'),patch.object(p.time,'sleep'),patch.object(p,'launch',side_effect=[(1,2,'a'),(3,4,'b')]) as start,patch.object(p,'state',side_effect=[dict(result=''),dict(result='100'),dict(draft='100'),{},{}]):
            lines,record=p.run(t,'มิน')
        self.assertEqual(start.call_count,2)
        self.assertEqual(d.focus.call_count,3)
        self.assertEqual(d.act.call_count,3)
        self.assertEqual(record['actions'][4]['action'],'switch')
        self.assertIn('ข้อความในร่าง · 100',lines)
    def test_point_in_inactive_app_switches_without_clicking_old_window(self):
        d=Mock()
        d.overview.return_value={}
        d.destination.return_value='DraftPad'
        d.observe.side_effect=[dict(token=str(i),w=1000,height=500,target=[510,10,990,950]) for i in (1,2,3,4,4)]
        t=self.team
        t.brief='มองทั้งจอ เปิดร่างแล้วพิมพ์ว่า “ทดสอบ”'
        t.ask.side_effect=[dict(action='open',app='DraftPad'),dict(action='open',app='SumPad'),
            dict(action='tap',label='Type a note',x=200,y=500),dict(action='type',app='DraftPad',text='ทดสอบ'),
            dict(done=True,evidence='ทดสอบ')]
        with patch.object(p,'Display',return_value=d),patch.object(p.vision,'snapshot'),patch.object(p.time,'sleep'),patch.object(p,'launch',side_effect=[(1,2,'a'),(3,4,'b')]),patch.object(p,'state',return_value={'draft':'ทดสอบ'}):
            lines,record=p.run(t,'มิน')
        self.assertEqual(d.focus.call_count,3)
        self.assertEqual(d.act.call_count,1)
        self.assertEqual(d.act.call_args.args[2],'chars')
        self.assertEqual(record['actions'][2]['action'],'switch')
    def test_no_input_after_interruption(self):
        d=Mock()
        d.overview.return_value={}
        t=self.team
        def decide(*args,**kw):
            d.check.side_effect=p.Stop('interrupted')
            return dict(action='open',app='SumPad')
        t.ask.side_effect=decide
        with patch.object(p,'Display',return_value=d),patch.object(p.vision,'snapshot'),patch.object(p,'launch') as start,self.assertRaises(work.Blocked):
            p.run(t,'มิน')
        start.assert_not_called()
    def test_private_disabled_apps(self):
        t=self.team
        t.o.windows.status.return_value=[dict(enabled=False,private=False,name='No'),dict(enabled=True,private=True,name='Hidden')]
        with patch.object(pilot_catalog,'registered',return_value={}):
            self.assertEqual(set(p.catalog(t.o)),set(p.BUILTINS))
    def test_paths_changed(self):
        with patch.object(pilot_catalog,'registered',return_value={}),self.assertRaises(work.Blocked):
            pilot_catalog.verify('Editor',Path('fake.exe'))
