import sys,unittest,tempfile,types
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import toolchains as tc,window_vision as w,runtimes as rt,desktop_actions as ui,lab,work,winrepo,engine,forge,windows_apps as apps

class Compilers(unittest.TestCase):
    def setUp(self):
        self.recipe=dict(compiler='testlang',extension='tl',packages=['testlang'],args=['build','-o','{out}','{source}'])
    def test_compiled_language_directive(self):
        for name,lang in [('C++','cpp'),('ซีพลัสพลัส','cpp'),('รัสต์','rust'),('Java','java'),('จาวา','java'),('TestLang','testlang')]:
            self.assertEqual(rt.instruction('เขียนด้วยภาษา '+name)[0],[lang])
            self.assertEqual(rt.canonical(apps.product('เตรียมคอมไพเลอร์ '+name)),lang)
        self.assertEqual(rt.instruction('ใช้ภาษา C++ หรือ Rust ห้ามใช้ Java'),(['cpp','rust'],{'java'}))
    def test_dynamic_compiled(self):
        self.assertNotIn('testlang',tc.BUILTIN)
        with tempfile.TemporaryDirectory() as tmp:
            o=engine.Office(Path(tmp),lambda *a,**kw:None)
            try:
                o.configure(dict(owner='ทดลอง',first='มิน'))
                team=types.SimpleNamespace(o=o,guard=lambda:None,report=lambda *a:None,brief='เขียนด้วยภาษา TestLang')
                with patch.object(tc.sdk,'provision',return_value=(Path(tmp),dict(version='1'))),patch.object(tc.sdk,'find_tool',return_value=Path(__file__)),patch.object(tc,'invoke',return_value=b''):
                    b=forge.authored(team.brief,lambda *a:dict(language='testlang',runtime=self.recipe,source='identity'),team=team)
                self.assertEqual(rt.extension(b),'tl')
                with patch.object(tc.sdk,'locate',side_effect=winrepo.Ineligible('changed')),self.assertRaises(winrepo.Ineligible):rt.resolve(b,o,team.guard)
                b['runtime']['recipe']['args'].append('/host')
                with self.assertRaises(ValueError):rt.extension(b)
            finally:o.db.close()
    def test_rejects_commands(self):
        changes=[dict(compiler='sh'),dict(packages=['-u']),dict(args=[';','{source}','{out}']),dict(compiler='cmd.exe --'),
                 dict(extension='../../x'),dict(compiler='c:/fake'),dict(packages=['https://example.org']),dict(compiler='apk'),
                 dict(args=['-o','{out}']),dict(args=['{source}','{out}','$(id)']),dict(shell=True)]
        for change in changes:
            with self.assertRaises(lab.Invalid):tc.spec('testlang',self.recipe|change)
        for bad in ['--root','curl x',';','../x','.','']:
            with self.assertRaises(lab.Invalid):tc.spec('cpp',{},[bad])
            with self.assertRaises(lab.Invalid):tc.spec('cpp',{},[],[bad])
    def test_never_download_on_check(self):
        with patch.object(tc.sdk,'current',return_value=None),patch.object(tc.sdk,'fetch',side_effect=AssertionError()):
            with self.assertRaises(winrepo.NoProduct):tc.sdk.provision('winlibs','g++',lambda:None,lambda m:None,True)
    def test_real_help_overrides_guessed_driver_order(self):
        recipe=tc.spec('testlang',dict(self.recipe,args=['{source}','-o','{out}']))
        with patch.object(tc,'invoke',side_effect=[b'  build     compile a project',b'usage: testlang build [-o output] [input]']):
            self.assertEqual(tc.driver(recipe,Path('testlang.exe'),'a'*64,lambda:None)['args'],self.recipe['args'])
        with patch.object(tc,'invoke',return_value=b'unknown format'):
            self.assertEqual(tc.driver(recipe,Path('testlang.exe'),'a'*64,lambda:None),recipe)
    def test_no_host_in_compiler(self):
        with patch.object(tc.subprocess,'run',return_value=Mock(returncode=0,stdout=b'abc')) as call:
            tc.invoke(Path(__file__),winrepo.filehash(Path(__file__)),'native-build-tl',['-o','app.exe','Main.tl'],b'PRIVATE')
            args=call.call_args.args[0]
            self.assertEqual(Path(args[0]).name,'PortableHost.exe')
            self.assertEqual(args[1:4],[__file__,winrepo.filehash(Path(__file__)),'native-build-tl'])
            self.assertFalse(call.call_args.kwargs.get('shell',False))
            self.assertNotIn('PRIVATE',' '.join(args))
            self.assertEqual(call.call_args.kwargs['input'],b'PRIVATE')
    def test_disabled(self):
        team=Mock();team.o.windows.allowed.return_value=False
        with self.assertRaises(work.Blocked):rt.bind(team,'ใบชา','cpp',{},'เขียนด้วยภาษา C++')

class Vision(unittest.TestCase):
    def action(self,goal='ดูจากภาพ',**choice):
        return w.action(dict(label='GREEN')|choice,dict(w=800,height=500),goal,ui.BLOCK)
    def test_desktop_explicit(self):
        for v in ['มองทั้งจอ','มองหน้าจอทั้งหมด','ใช้เมาส์จริง','ใช้คีย์บอร์ดจริง','มองหน้าจอทั้งจอ']:
            self.assertTrue(w.full(v))
        for v in ['ดูจากภาพ','ใช้เมาส์','ไม่ต้องมองทั้งจอ','พิมพ์ว่า “ใช้เมาส์จริง”']:
            self.assertFalse(w.full(v))
        team=Mock();team.o.profile.return_value={'desktop_input':False}
        with self.assertRaises(work.Blocked):w.perform(team,'มิน',Mock(),None,'มองทั้งจอ',lambda:None,'key',lambda *a:self.fail('capture'),ui.BLOCK,[],[])
    def test_desktop_scaling_and_interrupt(self):
        frame=dict(token='a',last=50,w=1280,height=720,rawW=3840,rawH=2160,target=[0,0,1000,1000])
        team=Mock();team.o.profile.return_value={}
        team.ask.return_value=dict(action='tap',label='GREEN',x=750,y=500)
        bridge=Mock(side_effect=[frame,dict(last=55),dict(frame,token='b',last=60)])
        with patch.object(w,'snapshot',return_value='png'),self.assertRaises(work.Blocked):
            w.perform(team,'มิน',Mock(),None,'มองทั้งจอ',lambda:None,'s',bridge,ui.BLOCK,[],[])
        self.assertEqual(bridge.call_count,3)
        self.assertEqual(bridge.call_args_list[1].kwargs,dict(physical=True,foreground=True,x=2880,y=1080,last=50,token='a'))
        self.assertEqual(bridge.call_args.kwargs['last'],55)
    def test_directed_input(self):
        self.assertEqual(self.action(action='tap',x=750,y=500)[2],dict(x=600,y=250))
        self.assertEqual(self.action(action='drag',x=750,y=500,x2=20,y2=80)[2]['x2'],16)
        self.assertEqual(self.action(action='wheel',direction='up',x=400,y=400)[2]['index'],120)
        self.assertEqual(self.action(action='key',key='left')[2]['index'],37)
    def test_text_only_from_owner(self):
        self.assertEqual(self.action('พิมพ์ว่า “ชื่อจริง”',action='chars',text='other')[2],dict(text='ชื่อจริง'))
        for goal in ['กดปุ่ม','พิมพ์ว่า https://example.com','พิมพ์ว่า =SUM(A1)','พิมพ์ว่า cmd']:
            with self.assertRaises(work.Blocked):self.action(goal,action='chars')
    def test_deny_unclear_and_dangerous(self):
        for x in [dict(action='tap',x=500,y=500,label='Save'),dict(action='key',key='enter'),dict(action='open'),dict(action='tap',x=-2,y=100),
                  dict(action='tap',x=True,y=300),dict(action='tap',x=800,y=1000),dict(action='chars'),dict(action='drag',x=20,y=400)]:
            with self.assertRaises(work.Blocked):self.action(**x)
    def test_target_must_be_named(self):
        o=Mock();o.windows.status.return_value=[]
        self.assertEqual(ui.target(o,'ควบคุมโปรแกรมที่เปิดอยู่ชื่อ Board แล้วคลิกสีเขียว'),('@foreground','Board','คลิกสีเขียว'))
        with self.assertRaises(work.Blocked):ui.target(o,'ควบคุมโปรแกรมที่เปิดอยู่')
    def test_disabling_prevents_capture(self):
        team=Mock();team.o.profile.return_value={'window_vision':False}
        with self.assertRaises(work.Blocked):w.perform(team,'มิน',Mock(),None,'ดูจากภาพ',lambda:None,'token',lambda *a: self.fail('capture'),ui.BLOCK,[],[])
    def test_no_finished_claim_when_frame_is_stale(self):
        team=Mock();team.o.profile.return_value={}
        team.ask.return_value={'done':True,'evidence':'สีเขียว'}
        with patch.object(w,'snapshot',return_value='png'),self.assertRaises(work.Blocked):
            w.perform(team,'มิน',Mock(),None,'ดูจากภาพ',lambda:None,'token',Mock(side_effect=[dict(token='a'),dict(token='b')]),ui.BLOCK,[],[])
