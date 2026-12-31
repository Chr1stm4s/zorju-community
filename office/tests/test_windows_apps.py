"""Simulated vendors and Windows in temporary profiles. No installer or network is invoked here."""
from pathlib import Path
import os,sys,threading,unittest,tempfile,json,hashlib,copy,time,types,contextlib,subprocess
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch,MagicMock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import winrepo as w,native_setup as setup,windows_apps as a,engine,work,packages,choose_tool,free_catalog,runtimes as rt,forge,lab

DATA=b'X'*4000
HASH=hashlib.sha256(DATA).hexdigest()
ID='Example.Marigold'
ORIGIN='https://marigold.example.org/'
URL='https://github.com/example/marigold/releases/download/3.2.1/marigold.exe'
ROW=dict(id=ID,name='Marigold',version='3.2.1')
SHOW=f"""Found Marigold [{ID}]
Version: 3.2.1
Publisher: Example Labs
Homepage: {ORIGIN}
Description: Marigold programming language for offline work.
License: MIT
Installer:
  Installer Type: inno
  Installer Url: {URL}
  Installer SHA256: {HASH}
"""
def noop(*a):pass
def item():return w.parse_show(ROW,SHOW)
def doc():
    return dict(PackageIdentifier=ID,PackageVersion='3.2.1',Publisher='Example Labs',PackageName='Marigold',
                PackageUrl=ORIGIN,License='MIT',ManifestType='merged',Tags=['programming','language'],
                Installers=[dict(Scope='user',Architecture='x64',InstallerType='inno',InstallerSha256=HASH,InstallerUrl=URL,
                  InstallerSwitches={'Custom':'/CURRENTUSER'},ProductCode='Marigold_is1',Commands=['marigold'],FileExtensions=['mg'])])
def meta():return w.parse_manifest(item(),doc())
def signed():return dict(signer='Example Labs',certificate='C'*40)
def proof():return dict(page=ORIGIN,relation='installer-link')
def download(i,folder,guard):
    p=folder/'vendor.exe';p.write_bytes(DATA)
    return p,meta()

class Selection(unittest.TestCase):
    def test_stable_versions(self):
        text="""Marigold 3.2 Example.Marigold.3.2 3.2.1
Marigold 3.11 Example.Marigold.3.11 3.11.0
Marigold Extensions Example.Extra 4.0
Marigold (Preview) Example.Preview 5.2"""
        with patch.object(w,'winget',return_value=text):
            self.assertEqual([x['id'] for x in w.search('Marigold',noop)],['Example.Marigold.3.11','Example.Marigold.3.2'])
            self.assertFalse(w.search('Sun',noop))
    def test_command_can_find_a_differently_named_distribution(self):
        text='Orchid for Windows Example.Orchid 3.2.1 Command: marigold'
        with patch.object(w,'winget',return_value=text) as query:
            self.assertEqual(w.search('marigold',noop),[])
            self.assertEqual(w.search('marigold',noop,command=True)[0]['id'],'Example.Orchid')
            self.assertEqual(query.call_args.args[0][-3:],['--command','marigold','--exact'])
    def test_installer_selection(self):
        self.assertEqual(item()['url'],URL)
        self.assertEqual(meta()['commands'],['marigold'])
        self.assertTrue(all(w.license_ok(v) for v in ['GPL-3.0','GPL-2.0-only','BSD-3-Clause','MIT OR Apache-2.0']))
        for txt in ['MIT OR paid','MIT (30 day trial)','Unknown','Proprietary','Commercial','Free for personal use','MIT AND paid','']:
            self.assertFalse(w.license_ok(txt))
        for old,new in [('MIT','Free trial'),('offline','paid'),('offline','requires a license key'),('offline','remote desktop'),('inno','portable (zip)'),
                       (URL,'http://bad.example.org/app.exe'),(URL,'https://foo.example.org/test.exe?key=secret'),(HASH,'x'*64),
                       ('Version: 3.2.1','Version: 3.2.4'),('Homepage:','Other:'),('Installer:','Agreements:\nInstaller:')]:
            with self.subTest(new=new),self.assertRaises(w.Ineligible):w.parse_show(ROW,SHOW.replace(old,new))
        with self.assertRaises(w.MissingUserScope):w.parse_show(ROW,'No applicable installer found')
    def test_replaced_source_rejected(self):
        source='Name winget\nArgument '+w.TRUST+'\nType Microsoft.PreIndexed.Package\nIdentifier Microsoft.Winget.Source_8wekyb3d8bbwe\nTrust Level Trusted|StoreOrigin'
        with patch.object(w,'winget',return_value=source) as cli:
            w.verify_source()
            for change in ('https://third.example.org',w.TRUST+'.example.org'):
                cli.return_value=source.replace(w.TRUST,change)
                with self.assertRaises(w.WindowsError):w.verify_source()
    def test_vendor_links(self):
        client=MagicMock()
        def page(url):
            html='<a href="/downloads/">Next</a>' if url==ORIGIN else '<a href="'+URL+'">Official</a>'
            return types.SimpleNamespace(mime='text/html',status=200,text=lambda:html)
        client.fetch.side_effect=page
        self.assertEqual(w.publisher_page(item(),noop,client),dict(page=ORIGIN+'downloads/',relation='installer-link'))
        for other in ('https://github.com/other/marigold/installer.exe','https://arbitrary.example.org/download.exe'):
            with self.assertRaises(w.Ineligible):w.publisher_page(item()|{'url':other},noop,client)
        self.assertFalse(w.same_site('https://github.com/example/other/',URL))
        self.assertFalse(w.same_site('https://example.org/',ORIGIN))
        self.assertTrue(w.same_site('https://github.com/Example/Marigold',URL))
    def test_metadata_lock(self):
        for k,bad in [('InstallerSha256','2'*64),('Architecture','arm64'),('InstallerUrl','https://mal.example.org/m.exe'),('InstallerType','exe'),
                    ('Scope','machine'),('Dependencies',['Other']),('ElevationRequirement','elevationRequired'),('Authentication',{'x':'secret'}),
                    ('InstallerAbortsTerminal',True),('DownloadCommandProhibited',True),('ProductCode','..\\bad')]:
            d=doc();d['Installers'][0][k]=bad
            with self.subTest(k=k),self.assertRaises(w.Ineligible):w.parse_manifest(item(),d)
        d=doc();d['Installers'][0]['ElevationRequirement']='elevatesSelf'
        self.assertEqual(w.parse_manifest(item(),d)['custom'],'/CURRENTUSER')
        d['Installers'][0].pop('InstallerSwitches')
        with self.assertRaises(w.Ineligible):w.parse_manifest(item(),d)
        for field in ('PackageVersion','PackageUrl','PackageIdentifier','Publisher','License','PackageName','ManifestType'):
            with self.assertRaises(w.Ineligible):w.parse_manifest(item(),doc()|{field:'other'})
    def test_files_in(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            p=folder/'test.exe';p.write_bytes(DATA)
            m=folder/'test.yaml';m.write_text(json.dumps(doc()),encoding='utf8')
            self.assertEqual(w.files_in(folder,item()),(p,meta()))
            p.write_bytes(DATA+b'changed')
            with self.assertRaises(w.Ineligible):w.files_in(folder,item())
            p.write_bytes(DATA)
            m.write_text('a: 1\na: 2',encoding='utf8')
            with self.assertRaises(w.Ineligible):w.files_in(folder,item())
            m.write_text(json.dumps(doc()),encoding='utf8')
            (folder/'extra.dll').write_bytes(DATA)
            with self.assertRaises(w.Ineligible):w.files_in(folder,item())
    def test_signature(self):
        result=types.SimpleNamespace(returncode=0,stdout=b'')
        with patch.object(setup,'child',return_value=result),patch.object(setup,'environment',return_value={}),patch.object(setup,'system32',return_value=Path.cwd()):
            for status in ('UnknownError','NotSigned','HashMismatch','Valid'):
                result.stdout=json.dumps(dict(status=status,type='Authenticode',subject='Example Labs',thumbprint='C'*40)).encode()
                if status!='Valid':
                    with self.assertRaises(setup.SetupError):setup.signature(Path('x.exe'))
                else:self.assertEqual(setup.signature(Path('x.exe')),signed())
    def test_argv_only(self):
        for key in ('../example','User/App','--flag','a.b;cmd','a.exe%PATH%','CON.File','pkg..test','Org.AUX'):
            self.assertFalse(w.safe_id(key))
        args=setup.recipe(item(),meta(),Path('test.exe'),Path('install here'))
        self.assertIn('/CURRENTUSER',args);self.assertIn('/NORESTART',args)
        self.assertNotIn('/ALLUSERS',args)
        with self.assertRaises(setup.SetupError):setup.recipe(item(),meta()|{'custom':'/CURRENTUSER /RUN=other.exe'},'app','path')
        self.assertNotIn('cmd.exe',str(args))
        for field in ('--ignore-security-hash','--accept-package-agreements','--override','--force'):self.assertNotIn(field,w.args_for(item()))
    def test_language_and_program_requests(self):
        for cmd,program in [('ติดตั้งภาษา Ruby ลง Windows','Ruby'),('หาโปรแกรมฟรี Shotcut จากเว็บผู้พัฒนาให้ดูก่อน','Shotcut'),
            ('ติดตั้งโปรแกรมฟรี GIMP บน Windows','GIMP'),('ติดตั้งภาษา รูบี้','Ruby'),('ติดตั้งภาษา Marigold','Marigold'),('หาโปรแกรมตัดต่อวิดีโอฟรีบน Windows','')]:
            self.assertEqual(packages.classify(cmd),'install')
            self.assertTrue(a.request(cmd))
            self.assertEqual(a.product(cmd),program)
        for cmd in ('หาโปรแกรมฟรีติดตั้งเฉพาะในออฟฟิศ','หาโปรแกรมไม่ต้องติดตั้งลง Windows','ติดตั้งโปรแกรมแบบพกพาเท่านั้น'):
            self.assertFalse(a.request(cmd))
        self.assertTrue(choose_tool.no_install('ยังไม่ต้องติดตั้ง'))
    def test_versions(self):
        for v in ('4.1.3-1-x64','4.1.3-1','4.1.3-1 (64-bit)'):self.assertTrue(setup.equal_version(v,'4.1.3-1'))
        for v in ('4.1.31','4.1.3-9','4.1.3-1-arm64'):self.assertFalse(setup.equal_version(v,'4.1.3-1'))

@unittest.skipUnless(os.name=='nt','Windows user install locks')
class Transactions(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name)
        self.registry=[]
        self.stack=contextlib.ExitStack();self.addCleanup(self.stack.close)
        def mock(target,**kw):return self.stack.enter_context(patch(target,**kw))
        mock('winrepo.local',return_value=self.base)
        self.cli=mock('winrepo.winget',return_value='')
        self.lookup=mock('winrepo.find',side_effect=lambda *a,**kw:[item()])
        self.site=mock('winrepo.publisher_page',return_value=proof())
        self.fetch=mock('winrepo.download',side_effect=download)
        self.sign=mock('native_setup.signature',return_value=signed())
        mock('native_setup.registry',side_effect=lambda:iter(self.registry))
        self.launch=mock('native_setup.launch',side_effect=self.fake)
        self.o=self.office()
        self.o.configure(dict(owner='ทดสอบ',first='มิน'))
        self.o.hire('บอส')
    def office(self):
        out=engine.Office(self.base/'office',lambda *a,**kw:None)
        self.addCleanup(out.db.close)
        return out
    def fake(self,argv,guard):
        guard()
        time.sleep(.02)
        root=setup.destination(ID)
        root.mkdir()
        (root/'bin').mkdir()
        (root/'bin/marigold.exe').write_bytes(DATA)
        (root/'bin/test.dll').write_bytes(DATA)
        self.registry.append(dict(scope='user',name='Marigold',version='3.2.1-x64',product='Marigold_is1',location=str(root),publisher='Example Labs'))
    def get(self,n=1,guard=noop):
        return self.o.windows.ensure('ติดตั้งภาษา Marigold','มิน',n,guard,noop,name='Marigold')
    def job(self,brief,expected='done'):
        self.o.say('มิน '+brief)
        j=self.o.jobs()[0]
        self.assertEqual(j['kind'],'install')
        self.o.sql("UPDATE jobs SET state='run' WHERE id=?",j['id'])
        self.o.execute(j)
        r=self.o.jobs()[0]
        self.assertEqual(r['state'],expected,r)
        if r['file']:return self.o.output/r['file']
    def offer_two(self):
        first=dict(item(),id='Example.Unavailable',name='Missing')
        self.lookup.side_effect=lambda *args,**kw:[first.copy(),item()]
        return MagicMock(return_value={'choice':1})
    def test_another_suitable_free_program_after_preflight_failure(self):
        ask=self.offer_two()
        self.sign.side_effect=[setup.NotApplicable('unverified'),signed()]
        reports=[]
        record,new=self.o.windows.ensure('หาโปรแกรมฟรีมาลง Windows','มิน',1,noop,reports.append,ask)
        self.assertTrue(new)
        self.assertEqual(record['item']['id'],ID)
        self.assertEqual(ask.call_count,2)
        self.assertEqual(self.fetch.call_count,2)
        self.assertNotIn('Missing',ask.call_args.args[1])
        self.assertTrue(any('unverified' in s for s in reports))
        self.launch.assert_called_once()
        self.assertFalse(a.receipt_path('Example.Unavailable').exists())
    def test_reselection_must_be_suitable(self):
        ask=self.offer_two()
        ask.side_effect=[{'choice':1},{'choice':0}]
        self.fetch.side_effect=w.MissingUserScope('not for this account')
        with self.assertRaises(w.NoProduct):
            self.o.windows.ensure('ติดตั้งโปรแกรมฟรีลง Windows','มิน',1,noop,noop,ask)
        self.assertEqual(ask.call_count,2)
        self.fetch.assert_called_once()
        self.launch.assert_not_called()
    def test_no_substitution_when_user_specifies_a_product(self):
        ask=self.offer_two()
        self.sign.side_effect=setup.NotApplicable('unverified')
        with self.assertRaises(setup.NotApplicable):
            self.o.windows.ensure('ติดตั้งโปรแกรม Missing ลง Windows','มิน',1,noop,noop,ask,name='Missing')
        ask.assert_not_called()
        self.fetch.assert_called_once()
        self.launch.assert_not_called()
    def test_no_substitution_when_installer_may_have_started(self):
        ask=self.offer_two()
        self.launch.side_effect=setup.NotApplicable('installer in progress')
        with self.assertRaises(setup.NotApplicable):
            self.o.windows.ensure('หาโปรแกรมฟรีมาลง Windows','มิน',1,noop,noop,ask)
        self.assertEqual(ask.call_count,1)
        self.launch.assert_called_once()
        self.fetch.assert_called_once()
    def test_job_preview_install_repeat_and_disable(self):
        p=self.job('หาโปรแกรม Marigold ลง Windows ให้ดูก่อน ยังไม่ต้องติดตั้ง')
        self.assertIn(ORIGIN,p.read_text(encoding='utf8'))
        self.launch.assert_not_called();self.fetch.assert_not_called()
        p=self.job('ติดตั้งภาษา Marigold ลง Windows')
        self.assertIn(HASH,p.read_text(encoding='utf8'))
        self.job('เช็กโปรแกรม Marigold บน Windows')
        self.job('ติดตั้งโปรแกรม Marigold จากเว็บผู้พัฒนา')
        self.launch.assert_called_once()
        self.o.say('มิน หยุดใช้โปรแกรม Marigold')
        self.assertFalse(self.o.windows.status()[0]['enabled'])
        with self.assertRaises(work.Blocked):self.get(4)
        self.o.say('มิน เปิดใช้โปรแกรม Marigold')
        self.assertTrue(self.o.windows.status()[0]['enabled'])
        self.o.configure(dict(owner='ทดสอบ',windows_auto=False))
        self.assertFalse(self.o.windows.allowed())
        with self.assertRaises(work.Blocked):self.get(5)
        self.launch.assert_called_once()
    def test_duplicate_jobs_use_one_transaction(self):
        with ThreadPoolExecutor(max_workers=2) as workers:res=list(workers.map(self.get,[1,2]))
        self.assertEqual(sorted([x[1] for x in res]),[False,True])
        self.assertEqual(res[0][0],res[1][0])
        self.launch.assert_called_once();self.fetch.assert_called_once()
        self.assertEqual(len(self.o.rack.status()),1)
        self.assertEqual(self.o.rack.status()[0]['result'],'verified')
    def test_offline_reuse_and_tamper(self):
        record,new=self.get()
        self.assertTrue(new)
        self.o.db.close()
        self.o=self.office()
        self.lookup.side_effect=AssertionError('downloaded twice')
        self.cli.side_effect=AssertionError('network')
        self.assertFalse(self.get(2)[1])
        self.assertEqual(record,self.o.windows.read(ID,noop))
        (setup.destination(ID)/'bin/marigold.exe').write_bytes(b'y'*4100)
        with self.assertRaises(work.Blocked):self.o.windows.read(ID,noop)
        with self.assertRaises(work.Blocked):self.get(3)
        self.launch.assert_called_once()
    def test_interrupt_before_launch(self):
        def stopped():
            if self.sign.called:raise work.Interrupted()
        with self.assertRaises(work.Interrupted):self.get(guard=stopped)
        self.launch.assert_not_called()
        self.assertFalse(a.receipt_path(ID).exists())
        self.assertFalse(self.o.windows.status())
    def test_late_registration_resumes_without_reinstall(self):
        with patch.object(setup,'complete',side_effect=work.Interrupted()):
            with self.assertRaises(work.Interrupted):self.get()
        self.assertNotIn('verified',a.load(ID))
        r,new=self.get(2)
        self.assertFalse(new);self.assertIn('verified',r)
        self.launch.assert_called_once()
    def test_install_return_code_is_not_success(self):
        self.launch.side_effect=None
        self.launch.return_value=None
        with self.assertRaises(work.Blocked):self.get()
        self.assertFalse(self.o.windows.status())
        self.assertEqual(self.o.rack.status()[0]['result'],'failed')
        with self.assertRaises(work.Blocked):self.get(2)
        self.launch.assert_called_once()
    def test_disabled_during_download(self):
        def revoke(*args):
            self.o.configure(dict(owner='ทดสอบ',windows_auto=False))
            return download(*args)
        self.fetch.side_effect=revoke
        with self.assertRaises(work.Blocked):self.get()
        self.launch.assert_not_called()
        self.sign.assert_not_called()
    def test_reject_invalid_signature_before_start(self):
        self.sign.side_effect=setup.SetupError('untrusted')
        with self.assertRaises(work.Blocked):self.get()
        self.launch.assert_not_called()
        self.assertFalse(a.receipt_path(ID).exists())
    def test_existing_install_is_not_replaced(self):
        self.registry.append(dict(name=ROW['name'],scope='machine',version='3.0.0',product='other',location='x'))
        with self.assertRaises(setup.Existing):self.get()
        self.fetch.assert_not_called()
        self.launch.assert_not_called()
    def test_parent_symlink_or_existing_target(self):
        dest=setup.destination(ID)
        dest.mkdir(parents=True)
        (dest/'retain.txt').write_text('before')
        with self.assertRaises(setup.Existing):self.get()
        self.assertEqual((dest/'retain.txt').read_text(),'before')
        self.launch.assert_not_called()
    def test_portable_missing_can_preview_without_saying_windows(self):
        with patch.object(self.o.cabinet,'select',side_effect=free_catalog.NoMatch('missing')):
            p=self.job('หาโปรแกรมฟรี Marigold ให้ดูก่อน ยังไม่ต้องติดตั้ง')
            self.assertIn(ORIGIN,p.read_text(encoding='utf8'))
            self.assertTrue(self.lookup.call_args.kwargs['listing'])
            self.job('หาโปรแกรมฟรี Marigold แบบพกพาเท่านั้น','blocked')
            self.lookup.assert_called_once()
            self.fetch.assert_not_called()
            self.launch.assert_not_called()
    def test_portable_missing_uses_normal_installer(self):
        with patch.object(self.o.cabinet,'select',side_effect=free_catalog.NoMatch('missing')):
            p=self.job('ติดตั้งโปรแกรม Marigold')
            self.assertIn(HASH,p.read_text(encoding='utf8'))
            self.launch.assert_called_once()
            self.job('ติดตั้งโปรแกรม Marigold แบบพกพาเท่านั้น','blocked')
            self.launch.assert_called_once()
    def test_automatic_runtime_without_adapter_and_prompt_constraints(self):
        team=types.SimpleNamespace(o=self.o,j={'id':22},brief='สร้างเครื่องมือเรียงรายการ',guard=noop,report=noop)
        def select(spec,data,t):
            request=json.loads(data)
            self.assertIn('additional_interpreters',request)
            return dict(language='Marigold',source='emit(upper(stdin))',
                        runtime=dict(product='Marigold',command='marigold',extension='mg'))
        with patch.object(rt.installed_runner,'existing',return_value=None):
            code=forge.authored(team.brief,select,team=team,who='บอส')
        self.assertEqual(code['language'],'marigold')
        self.assertEqual(rt.extension(code),'mg')
        self.launch.assert_called_once()
        def script(exe,digest,args,body,*,copy_as):
            self.assertEqual(exe.name,'marigold.exe')
            self.assertEqual(digest,HASH)
            self.assertEqual(args,[])
            self.assertEqual(copy_as,'script-mg')
            self.assertIn(b'emit(upper(stdin))',body)
            return body[-1:].upper()
        cases=[dict(input=x,expected=x.upper()) for x in 'abc']
        with patch.object(rt.capsule,'run',side_effect=script) as call:
            self.assertEqual(forge.check(code['source'],cases,'marigold',payload=code,office=self.o,guard=noop),3)
            self.assertEqual(call.call_count,6)
            row=self.o.shelf.install(code,cases,'บอส',dict(id=22,rev=1),3,noop)
            self.assertTrue((self.o.shelf.folder(row)/'source.mg.txt').is_file())
            self.assertEqual(self.o.shelf.use(code['name'],'x',noop),'X')
            self.o.windows.enable('Marigold',False)
            with self.assertRaises(work.Blocked):self.o.shelf.use(code['name'],'y',noop)
    def test_language_constraint_is_not_overridden(self):
        team=types.SimpleNamespace(o=self.o,j={'id':22},brief='ใช้ภาษา Marigold ไม่ต้องติดตั้ง',guard=noop,report=noop)
        with patch.object(rt.installed_runner,'existing',return_value=None):
            with self.assertRaises(work.Blocked):rt.bind(team,'บอส','marigold',{},team.brief)
        self.assertFalse(self.lookup.called)
        self.launch.assert_not_called()
        self.assertEqual(rt.options('เขียนด้วยภาษา Ruby หรือ Lua',[],team)[0],['ruby','lua'])
        self.assertIn('ruby',rt.options('ห้ามใช้ Ruby',[],team)[2])
        with self.assertRaises(lab.Invalid):
            forge.authored('ห้ามใช้ Ruby',lambda *a:dict(language='ruby',source='x'),team=team)
        self.o.configure(dict(owner='ทดสอบ',windows_auto=False))
        with self.assertRaises(work.Blocked):rt.options('ขอใช้ภาษา Marigold',[],team)
        self.launch.assert_not_called()
    def test_non_interpreter_not_installed_as_language(self):
        def mismatch(*a):
            p,m=download(*a)
            return p,m|{'commands':['different']}
        self.fetch.side_effect=mismatch
        team=types.SimpleNamespace(o=self.o,j={'id':23},brief='ใช้ภาษา Marigold',guard=noop,report=noop)
        with self.assertRaises(w.Ineligible):rt.bind(team,'บอส','marigold',{},team.brief)
        self.launch.assert_not_called()
    def test_program_cannot_supply_switches_or_paths(self):
        for req in [dict(product='../../bad'),dict(command='a --install'),dict(extension='../a'),dict(argv=['-e']),
               dict(extension='exe'),dict(command='cmd'),dict(url='https://bad.example.org/install.exe')]:
            with self.assertRaises(lab.Invalid):rt.descriptor('marigold',req)
        self.launch.assert_not_called()

class ExtraScopes(unittest.TestCase):
    def test_whole_machine_is_explicit(self):
        for cmd in ['ติดตั้งโปรแกรม Notepad++ ทั้งเครื่อง','ลงทั้งเครื่อง','ติดตั้งภาษา Marigold ให้ทุกบัญชี','โปรแกรมสำหรับทุกบัญชี']:
            self.assertTrue(a.whole_machine(cmd),cmd)
        for cmd in ['ติดตั้งใน Windows','ติดตั้งโปรแกรมฟรี ไม่ต้องลงทั้งเครื่อง','ห้ามติดตั้งทั้งเครื่อง','ลงเฉพาะบัญชีนี้','ลงทั้งเครื่องไม่ได้ ขอเฉพาะบัญชีนี้']:
            self.assertFalse(a.whole_machine(cmd),cmd)
        d=doc()
        with self.assertRaises(w.Ineligible):w.parse_manifest(item()|{'scope':'machine'},d)
        d['Installers'][0].update(Scope='machine',ElevationRequirement='elevationRequired')
        self.assertTrue(w.parse_manifest(item()|{'scope':'machine'},d))
        with self.assertRaises(w.Ineligible):w.parse_manifest(item(),d)
        with self.assertRaises(w.Ineligible):w.args_for(item()|{'scope':'foo'})
    def test_machine_install_uses_exact_after_final_recheck(self):
        exact=item()|{'scope':'machine'}
        with patch.object(setup,'locked_file',return_value=contextlib.nullcontext()),patch.object(setup,'complete',side_effect=lambda r:r),\
             patch.object(setup,'signature',return_value=signed()),patch.object(setup,'no_conflict'),patch.object(w,'winget',return_value=''),\
             patch.object(w,'verify_source'),patch.object(w,'inspect',return_value=exact):
            result=setup.machine_install(exact,meta(),Path('not-real'),proof(),noop,noop,noop)
            self.assertEqual(result['item'],exact)
            args=w.winget.call_args.args[0]
            self.assertEqual(args[0],'install')
            for flag,value in [('--source','winget'),('--scope','machine'),('--id',ID),('--version','3.2.1'),('--architecture','x64')]:
                self.assertEqual(args[args.index(flag)+1],value)
            self.assertIn('--no-upgrade',args)
            self.assertIn('--skip-dependencies',args)
            self.assertNotIn('--override',args)
            w.winget.reset_mock()
            w.inspect.return_value=dict(exact,sha256='0'*64)
            with self.assertRaises(setup.SetupError):setup.machine_install(exact,meta(),Path('invalid'),proof(),noop,noop,noop)
            with self.assertRaises(setup.SetupError):setup.machine_install(item(),meta(),Path('invalid'),proof(),noop,noop,noop)
            with self.assertRaises(setup.SetupError):setup.machine_install(exact,meta(),Path('invalid'),dict(page=ORIGIN,relation='publisher-site'),noop,noop,noop)
            w.winget.assert_not_called()
    def test_no_system_scope_from_auto_language(self):
        with tempfile.TemporaryDirectory() as tmp:
            o=engine.Office(Path(tmp),noop)
            try:
                with patch.object(w,'find') as lookup:
                    with self.assertRaises(work.Blocked):o.windows.ensure('ใช้ภาษา','a',1,noop,noop,name='Marigold',machine=True)
                    with self.assertRaises(work.Blocked):o.windows.ensure('ลงทั้งเครื่อง','a',1,noop,noop,name='Marigold',machine=True,preflight=noop)
                    lookup.assert_not_called()
            finally:o.db.close()
    def test_archive_cannot_be_run_as_windows_setup(self):
        import runtime_archive
        url=URL[:-3]+'zip'
        portable=SHOW.replace('Type: inno','Type: portable (zip)').replace(URL,url)
        with self.assertRaises(w.InterpreterArchive) as e:w.parse_show(ROW,portable)
        candidate=e.exception.item
        d=doc();s=d['Installers'][0]
        del s['Scope'],s['InstallerSwitches']
        s.update(InstallerType='zip',InstallerUrl=url,NestedInstallerType='portable',NestedInstallerFiles=[dict(RelativeFilePath='bin/Marigold.exe')])
        m=w.parse_manifest(candidate,d)
        self.assertEqual(runtime_archive.member(m,'marigold'),'bin/Marigold.exe')
        with self.assertRaises(w.Ineligible):w.parse_manifest(item(),d)
        for bad in ('../bad.exe','../marigold.exe','a//marigold.exe','C:/Marigold.exe','COM1:/marigold.exe'):
            with self.assertRaises(w.Ineligible):runtime_archive.member({'members':[dict(RelativeFilePath=bad)]},'marigold')
        s.update(InstallerSwitches={'Custom':'x'})
        with self.assertRaises(w.Ineligible):w.parse_manifest(candidate,d)
        s.pop('InstallerSwitches')
        s.update(NestedInstallerType='inno')
        with self.assertRaises(w.Ineligible):w.parse_manifest(candidate,d)
    def test_vendor_archive_hash_is_bound_to_link(self):
        client=MagicMock()
        moved=URL.replace('/download/','/archives/')
        text='<a href="'+moved+'">Older release</a> '+HASH
        client.fetch.return_value=types.SimpleNamespace(status=200,mime='text/html',text=lambda:text)
        self.assertEqual(w.publisher_page(item(),noop,client)['relation'],'publisher-hash')
        text=text.replace(HASH,'0'*64)
        with self.assertRaises(w.Ineligible):w.publisher_page(item(),noop,client)
    def test_unknown_language_needs_declared_command(self):
        self.assertEqual(rt.descriptor('marigold',{}),('Marigold','marigold',''))
        self.assertEqual(rt.validate_choice(item(),meta(),'marigold','marigold',''),'mg')
        for command,extension in [('metal','mg'),('marigold','js')]:
            with self.assertRaises(w.Ineligible):rt.validate_choice(item(),meta(),'marigold',command,extension)
        with self.assertRaises(w.Ineligible):rt.validate_choice(item()|{'description':'unrelated app'},meta()|{'tags':[]},'marigold','marigold','mg')

class SpokenLanguage(unittest.TestCase):
    def test_voice_selects_builtin_and_never_downloads(self):
        with tempfile.TemporaryDirectory() as tmp:
            calls=[]
            o=engine.Office(Path(tmp),lambda event,**data:calls.append(data))
            try:
                o.configure(dict(first='บอส',owner='ทดสอบ'))
                with patch('winrepo.winget',side_effect=AssertionError('network')),patch('native_setup.launch',side_effect=AssertionError('installer')):
                    o.say('บอส เตรียมภาษาไพทอน')
                    j=o.jobs()[0];self.assertEqual(j['kind'],'install')
                    o.sql("UPDATE jobs SET state='run' WHERE id=?",j['id']);o.execute(j)
                    self.assertEqual(o.jobs()[0]['state'],'done',o.jobs()[0])
                    self.assertIn('Python พร้อมใช้',(o.output/o.jobs()[0]['file']).read_text(encoding='utf8'))
                    o.say('บอส เขียนภาษาอะไรได้บ้าง')
                    self.assertIn('Python',next(data['body'] for data in reversed(calls) if data.get('title')=='ภาษาสำหรับสร้างเครื่องมือ'))
                    self.assertEqual(len(o.jobs()),1)
            finally:o.db.close()
    def test_metadata_not_mixed_with_generic_program(self):
        for line,lang in [('เตรียมภาษาไพทอน','Python'),('เตรียมภาษา TypeScript','TypeScript'),('เช็กตัวรันภาษาเพิร์ล','Perl'),
                            ('ลงภาษา รูบี้','Ruby'),('หาภาษา Fennel ให้ดูก่อน','Fennel')]:
            self.assertTrue(a.ORDER.search(line))
            self.assertEqual(a.product(line),lang,line)
    def test_reverse_order_verifier_ignores_wrong_test_key(self):
        import quality
        goal='กลับลำดับรายการคั่นด้วยจุลภาค ตัดช่องว่างหัวท้ายและข้ามค่าว่าง'
        cases,repairs=quality.audit(goal,[dict(input='z, ,y,a,a',expected='a,a,y,z,')])
        self.assertEqual(cases[0]['expected'],'a,a,y,z')
        self.assertEqual(len(repairs),1)
        for extra in [' แล้วเรียง',' ยกเว้นรายการแรก',' ไม่ต้องกลับ',' แปลงตัวพิมพ์',' พร้อมลบรายการซ้ำ']:
            self.assertIsNone(quality.contract(goal+extra))
