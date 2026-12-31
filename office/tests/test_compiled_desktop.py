import sys,unittest,tempfile,types,json,base64,hashlib
from pathlib import Path
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine,runtimes as rt,lab,dotnet_tools as clr,winrepo as repo,work,desktop_actions as ui,packages,forge,windows_apps

def noop(*args,**kwargs):pass
def view(label='Advanced view',ops=('toggle',),value='Off',token='t',identity='1'):
    return dict(token=token,title='App',rows=[dict(label=label,ops=ops,enabled=True,identity=identity,role='CheckBox',value=value,id='abc',state='')])

class Compiler(unittest.TestCase):
    def test_empty_output_preserves_diverse_tests_for_repair(self):
        import quality
        tests=[dict(input='one',expected='1'),dict(input='two',expected='2')]
        self.assertEqual(quality.dispute('numbers',tests,'',lambda *a:self.fail('extra model call'),
                        'csharp',lambda inputs:['','']),(tests,[]))
    def test_language_orders(self):
        for name,lang in [('C#','csharp'),('ซีชาร์ป','csharp'),('VB.NET','vbnet'),('Visual Basic .NET','vbnet')]:
            self.assertEqual(rt.canonical(name),lang)
            self.assertEqual(rt.instruction('เขียนด้วยภาษา '+name)[0],[lang])
            self.assertEqual(packages.classify('เตรียมคอมไพเลอร์ '+name),'install')
        self.assertEqual(rt.instruction('ห้ามใช้ภาษา C#')[1],{'csharp'})
    def test_libraries(self):
        self.assertEqual(clr.packages('เตรียมไลบรารี Newtonsoft.Json',[]),['newtonsoft.json'])
        self.assertEqual(packages.classify('เตรียมไลบรารี Newtonsoft.Json'),'install')
        self.assertTrue(windows_apps.request('เตรียมไลบรารี Newtonsoft.Json'))
        self.assertEqual(clr.namespaces('using System;\nusing Newtonsoft.Json.Linq;\nusing Foo.Bar;'),['Newtonsoft.Json','Foo.Bar'])
        for bad in [['../x'],['-x'],['abc;'],['http://bad'],['B','C','D','E'],['one',None],{},['a..b']]:
            with self.assertRaises(lab.Invalid):clr.packages('',bad)
        with self.assertRaises(lab.Invalid):clr.packages('ไม่ต้องใช้ไลบรารี',['One'])
        with self.assertRaises(lab.Invalid):clr.packages('ใช้ไลบรารี One',['Two'])
    def test_catalog_trust(self):
        entry=dict(listed=True,catalogEntry='https://api.nuget.org/v3/catalog0/data/1.2/demo.1.0.0.json',
                   packageContent='https://api.nuget.org/v3-flatcontainer/demo/1.0.0/demo.1.0.0.nupkg')
        data=dict(id='demo',version='1.0.0',licenseExpression='MIT',packageHashAlgorithm='SHA512',
                  packageHash=base64.b64encode(hashlib.sha512(b'x').digest()).decode())
        for e,m in [({'listed':False},{}),({'catalogEntry':'https://wrong.invalid/a'},{}),({},dict(licenseExpression='trial')),
                    ({},dict(vulnerabilities=[1])),({},dict(packageHash='wrong')),({},dict(deprecation=True)),({},dict(version='2'))]:
            with patch.object(clr,'fetch',side_effect=[json.dumps({'versions':['1.0.0','2.0.0-alpha']}),json.dumps(entry|e),json.dumps(data|m),b'x']):
                with self.assertRaises(repo.Ineligible):clr.download('demo',noop)
        with patch.object(clr,'fetch',return_value=b'bad'):
            with self.assertRaises(repo.Ineligible):clr.download(clr.KIT,noop)
    def test_no_install_or_hidden_network(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(clr,'download',side_effect=AssertionError('download')):
            o=engine.Office(Path(folder),noop)
            try:
                o.configure(dict(first='มิน',owner='test'))
                team=types.SimpleNamespace(o=o,brief='ตรวจภาษา C# ไม่ต้องติดตั้ง',guard=noop,report=noop)
                with self.assertRaises(repo.NoProduct):rt.bind(team,'มิน','csharp',{},team.brief)
                o.configure(dict(owner='test',windows_auto=False))
                with self.assertRaises(work.Blocked):rt.bind(team,'มิน','csharp',{},'')
            finally:o.db.close()
    def test_forge_infers_library(self):
        team=types.SimpleNamespace(o=types.SimpleNamespace(windows=Mock()),brief='ใช้ภาษา C#')
        answer=lambda *a:dict(language='C#',source='using Newtonsoft.Json;\nclass Program{}')
        with patch.object(clr,'bind',return_value={}) as bind:
            forge.authored('เขียนด้วยภาษา C#',answer,team=team,who='มิน')
            self.assertEqual(bind.call_args.args[3],['newtonsoft.json'])

class Desktop(unittest.TestCase):
    def test_only_owner_target(self):
        o=Mock();o.windows.status.return_value=[dict(id='A.One',name='One',private=False),dict(id='Z.Private',name='Private',private=True)]
        self.assertEqual(ui.target(o,'เปิดโปรแกรม One แล้วกด Select'),('A.One','One','กด Select'))
        for x in ['เปิดโปรแกรม OneMore','เขียนถึงโปรแกรม One','เปิดโปรแกรม Private','เปิดโปรแกรม One แล้วอย่ากด','เปิดโปรแกรม One https://bad']:
            with self.assertRaises(ui.Blocked):ui.target(o,x)
        self.assertEqual(packages.classify('เปิดโปรแกรม One แล้วกดปุ่ม Select'),'desktop')
        self.assertNotEqual(packages.classify('จดว่า เปิดโปรแกรม One'),'desktop')
    def test_dangerous_and_ambiguous(self):
        for label in ['Delete','Upload','Pay','Send','ส่งข้อมูล','Export','บันทึก','Run','Save','Accept','password','Yes','ซื้อเลย','']:
            with self.assertRaises(ui.Blocked):ui.resolve_step(view(label,['click']),('กด',label,''))
        v=view();v['rows']*=2
        with self.assertRaises(ui.Blocked):ui.resolve_step(v,('ติ๊ก','Advanced view',''))
    def test_observe_before_after(self):
        self.assertTrue(ui.verified(view(),view(token='new',value='On'),0,'toggle',''))
        self.assertFalse(ui.verified(view(),view(token='new',identity='changed',value='On'),0,'toggle',''))
        self.assertFalse(ui.verified(view(),view(token='new'),0,'click',''))
        self.assertEqual(ui.resolve_step(view(value='On'),('ติ๊ก','Advanced view',''))[1],'already')
        self.assertEqual(ui.explicit('กรอกช่อง Search ว่า tea แล้วกดปุ่ม Find'),[('set','Search','tea'),('กด','Find','')])
    def test_model_cannot_supply_arbitrary_action(self):
        for response in [dict(index=0,action='click'),dict(index=0,action='set'),dict(index=True,action='toggle'),dict(done=True),dict(index=-1,action='toggle')]:
            t=types.SimpleNamespace(model=True,ask=lambda *a:response)
            with self.assertRaises(ui.Blocked):ui.plan_step(t,'มิน',view(),'x',[])
    def test_visibility_goals(self):
        self.assertEqual(ui.switch_goal('ให้เห็นตัวเลือกเพิ่มเติม'),'On')
        self.assertEqual(ui.switch_goal('ซ่อนแถบเครื่องมือ'),'Off')
        self.assertIsNone(ui.switch_goal('แสดงข้อมูลแล้วดูรายละเอียด'))
        t=Mock();t.ask.return_value=dict(index=0,action='toggle')
        self.assertEqual(ui.plan_step(t,'มิน',view(value='On'),'ให้เห็นปุ่ม',[])[1],'already')
        with self.assertRaises(ui.Blocked):
            ui.plan_step(t,'มิน',view(value='On'),'ดูรายละเอียด',[dict(identity='1',action='toggle')])
    def test_one_toggle_stops_on_verified_state(self):
        for old,new,goal in [('Off','On','ให้เห็นตัวเลือกเพิ่มเติม'),('On','Off','ซ่อนตัวเลือกเพิ่มเติม'),('On','On','ให้เห็นตัวเลือกเพิ่มเติม')]:
            t=Mock();t.brief='เปิดโปรแกรม Character Map เพื่อ'+goal;t.j=dict(id=1,rev=1)
            t.o.windows.status.return_value=[]
            t.o.profile.return_value={};t.o.get.return_value=False;t.o.desktop_sessions={}
            t.ask.side_effect=[dict(index=0,action='toggle')]
            with patch.object(ui,'executable',return_value=('exe','h')),patch.object(ui,'start'),patch.object(ui,'bridge') as bridge,patch.object(ui,'observe',side_effect=[view(value=old),view(value=new,token='t2')]):
                lines,proof=ui.perform(t,'มิน')
                self.assertEqual(len(proof['actions']),int(old!=new))
                self.assertEqual(bridge.call_count,int(old!=new))
                t.ask.assert_called_once()
    def test_disabled_or_replayed_prevents_launch(self):
        t=Mock();t.brief='เปิดโปรแกรม Character Map';t.j=dict(id=5,rev=1)
        t.o.windows.status.return_value=[]
        with patch.object(ui,'start',side_effect=AssertionError('unexpected launch')):
            t.o.profile.return_value={'desktop_control':False}
            with self.assertRaises(ui.Blocked):ui.perform(t,'มิน')
            t.o.profile.return_value={}
            t.o.get.return_value=True
            with self.assertRaises(ui.Blocked):ui.perform(t,'มิน')
