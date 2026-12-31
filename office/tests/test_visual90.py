"""Offline checks for the visual controller. The separate opt-in test runs actual Windows apps."""
import sys,unittest,tempfile
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import visual_pilot as v,desktop_actions as ui,work
class Visual(unittest.TestCase):
    def setUp(self):
        self.frame=dict(client=[1300,90,800,400],rawW=3200,rawH=1280)
        t=self.t=Mock(brief='มองทั้งจอ ใช้ภาพล้วน สร้างร่างในโปรแกรมวาดรูป',model='local')
        t.j=dict(id=42,rev=1,kind='desktop')
        t.o.get.return_value=None
        t.o.profile.return_value={}
        t.o.windows.status.return_value=[]
    def test_explicit_and_default(self):
        self.assertTrue(v.explicit('มองทั้งจอ ใช้ภาพล้วน เปิด Excel'))
        self.assertTrue(v.requested('มองทั้งจอ วาดรูปสี่เหลี่ยม'))
        self.assertFalse(v.requested('มองทั้งจอ คำนวณ 9 บวก 7'))
        self.assertFalse(v.requested('พิมพ์ว่า มองทั้งจอ ใช้ภาพล้วน'))
    def test_client_position(self):
        self.assertEqual(v.coords(dict(action='tap',x=250,y=750),self.frame,None),dict(x=1500,y=390))
        self.assertEqual(v.coords(dict(action='drag',x=100,y=250,x2=900,y2=750),self.frame,(500,0,1000,500)),
                         dict(x=1740,y=140,x2=2060,y2=240))
    def test_invalid_points(self):
        for x in [-1,0,1000,'120',1.5,True,None]:
            with self.assertRaises(v.Stop):v.coords(dict(action='tap',x=x,y=300),self.frame,None)
        with self.assertRaises(v.Stop):v.coords(dict(action='tap',x=1,y=300),dict(self.frame,rawW=1600),None)
    def test_prohibited_actions(self):
        for row in [dict(action='type',text=x) for x in ['https://site','hello\nbar','=2+1','run.exe','powershell','test@host','a\\b']]+[
            dict(action='key',key='enter'),dict(action='tap',x=1,y=2,label='Remove'),dict(action='run')]:
            row.setdefault('label','field')
            with self.assertRaises(v.Stop):v.parameters(row,self.frame,None,ui.BLOCK)
    def test_typing_and_wheel(self):
        self.assertEqual(v.parameters(dict(action='type',label='หัวข้อ',text='ชาร้อน 27'),self.frame,None,ui.BLOCK),('chars',{'text':'ชาร้อน 27'}))
        self.assertEqual(v.parameters(dict(action='wheel',label='list',direction='up',x=500,y=500),self.frame,None,ui.BLOCK)[1]['index'],120)
    def test_disabled(self):
        for key in ['desktop_control','desktop_input','window_vision']:
            self.t.o.profile.return_value={key:False}
            with self.assertRaises(v.Stop):v.run(self.t,'a')
        self.t.ask.assert_not_called()
    def test_no_replay(self):
        for slot in ['desktop-attempt/42/1','pilot-scheduled/42']:
            self.t.o.get.side_effect=lambda key:key==slot
            with self.assertRaises(v.Stop):v.run(self.t,'a')
            self.t.ask.assert_not_called()
    def test_generic_menu_alias(self):
        path=Path('generic.exe')
        with patch.object(v.pilot,'catalog',return_value={'generic':('@windows','generic',path)}),patch.object(v,'menu',return_value={'New editor':path}),patch.object(v,'running',return_value={'Another':Path('abc.exe'),'Slack':Path('slack.exe')}):
            self.assertEqual(v.catalog(self.t),{'New editor':('@windows','generic',path),'Another':('@running','Another',Path('abc.exe'))})
    def test_changed_menu_path(self):
        with patch.object(v,'menu',return_value={}),self.assertRaises(work.Blocked):
            v.connect(self.t.o,('@menu','Editor',Path('other.exe')),lambda:None)
    def test_no_unlisted_launch(self):
        d=Mock()
        from contextlib import nullcontext
        d.take.side_effect=nullcontext
        d.overview.return_value={'image':'screen'}
        self.t.ask.return_value=dict(action='open',app='not-found')
        with patch.object(v,'Desktop',return_value=d),patch.object(v,'catalog',return_value={}),patch.object(v,'connect') as start,self.assertRaises(v.Stop):
            v.run(self.t,'staff')
        start.assert_not_called()

    def scenario(self,decisions,frames):
        from contextlib import nullcontext,ExitStack
        d=self.d=Mock(hwnd=72)
        d.take.side_effect=nullcontext
        d.overview.return_value={'image':'screen'}
        self.t.ask.side_effect=decisions
        self.t.brief='มองทั้งจอ ใช้ภาพล้วน ใส่ชื่อว่า "ABC"'
        proc=Mock(pid=1)
        with ExitStack() as stack:
            for obj,name,ret in [(v,'Desktop',d),(v,'catalog',{'X':('id','X')}),(v,'connect',(proc,'path','hash')),
                                  (v.pilot_catalog,'pid_path','path'),(v.winrepo,'filehash','hash'),(v.time,'sleep',None)]:
                stack.enter_context(patch.object(obj,name,return_value=ret))
            stack.enter_context(patch.object(v,'observe',side_effect=[
                dict(self.frame,token=token,detail=token,image='screen') for token in frames]))
            return v.run(self.t,'staff')
    def test_stale_click_never_sent(self):
        with self.assertRaises(v.Stop):
            self.scenario([dict(action='open',app='X'),dict(action='tap',x=125,y=850,label='area'),dict(action='blocked')],['a','b','b'])
        self.d.act.assert_not_called()
    def test_reviewer_must_see_result(self):
        commands=[dict(action='open',app='X'),dict(action='tap',x=250,y=800,label='field'),
                  dict(action='done'),dict(action='type',label='field',text='XYZ'),
                  dict(action='type',label='field',text='ABC'),dict(action='done'),
                  dict(ok=False,missing='title'),dict(action='blocked')]
        with self.assertRaises(v.Stop):self.scenario(commands,['a','a','b','b','c'])
        self.assertEqual(self.d.act.call_count,2)
        self.assertEqual(self.d.act.call_args.args[-1]['text'],'ABC')
        self.assertEqual(self.t.ask.call_args_list[-2].kwargs['images'],['c'])
