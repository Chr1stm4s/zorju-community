"""Offline deterministic tests. No real network, package installs, or owner settings."""
from pathlib import Path
import sys,json,threading,tempfile,unittest,io,zipfile,time,struct,stat
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine,free_catalog as catalog,cabinet,choose_tool,converters,cli_skill,capsule,work,brain,evidence
from internet import Answer
commit='b'*40

def zipdata(files,comment=b''):
    mem=io.BytesIO()
    with zipfile.ZipFile(mem,'w') as z:
        for name,b in files:z.writestr(name,b)
        z.comment=comment
    return mem.getvalue()
def console():
    demo=bytearray(512)
    demo[:2]=b'MZ'
    struct.pack_into('<I',demo,60,64)
    demo[64:68]=b'PE\0\0'
    for offset,n in ((4,0x8664),(22,2),(24,0x20b),(92,3)):struct.pack_into('<H',demo,64+offset,n)
    return bytes(demo)
def manifest(name='bluebird',**edits):
    m=dict(description='Fast CSV command line toolkit',version='2.1.2',homepage='https://github.com/example/'+name,
       license='MIT',bin=name+'.exe',url='https://github.com/example/'+name+'/releases/download/v2.1.2/'+name+'.exe',
       hash=catalog.sha(console()))
    return m|edits
def zipped(**changes):
    item=manifest(**changes)
    return zipdata([('Main-master/bucket/bluebird.json',json.dumps(item))],commit.encode())
def info(**changes):
    return catalog.entry('bluebird',json.dumps(manifest(**changes)).encode(),commit)
class Discovery(unittest.TestCase):
    def test_each_executable_step_can_be_handed_off(self):
        import workshop
        for tool in set(brain.TOOLS)-{'invent'}:
            self.assertTrue(workshop.pattern(tool,False,False),tool)
    def test_new_name_no_allowlist(self):
        tools=catalog.unpack_index(zipped())
        self.assertEqual(list(tools),['bluebird'])
        choose_tool.validate('หาโปรแกรมฟรี ไม่ต้องเสียเงิน ไม่ต้องสมัครสมาชิก')
        self.assertEqual(choose_tool.choose(tools.values(),'',choose_tool.features('หาโปรแกรมสำหรับ CSV'),'')[0]['name'],'bluebird')
        self.assertFalse(choose_tool.choose(tools.values(),'unrelated',['csv'],''))
        self.assertEqual(catalog.executable(info(),console()),console())
        self.assertEqual(choose_tool.specified('ติดตั้งโปรแกรม BlueBird'),'bluebird')
        self.assertTrue(choose_tool.searching('หาเครื่องมือฟรีจัดการ CSV ไม่ต้องติดตั้ง'))
        self.assertFalse(choose_tool.searching('หาเครื่องมือฟรีสำหรับ CSV มาติดตั้งให้หน่อย'))
    def test_licensed_portable_only(self):
        for values in [dict(license='Trial'),dict(license='Proprietary'),dict(license='MIT|Commercial'),dict(license='Unknown'),
            dict(license={'identifier':'Freeware'}),dict(license='Freeware'),dict(description='Paid trial subscription'),
            dict(description='Remote shell and credential manager'),dict(pre_install='ignored'),
            dict(post_install='no'),dict(persist='store'),dict(depends='another'),dict(shortcuts=[['a']]),
            dict(architecture={'64bit':dict(installer=dict(script=['x']))}),dict(env_set={'X':'1'}),
            dict(bin='../bluebird.exe'),dict(bin=['one.exe','two.exe']),dict(bin='tool.cmd'),dict(bin='C:\\b.exe'),
            dict(homepage='https://github.com/another/bluebird'),dict(hash='a'*40),dict(hash='sha512:zzz'),
            dict(url='http://github.com/example/bluebird/releases/download/v2.1.2/bluebird.exe'),
            dict(url='https://evil.example/download/bluebird.exe'),dict(url='https://github.com/example/bluebird/releases/download/../../a.exe'),
            dict(url='https://github.com/example/bluebird/releases/download/v2.1.2/setup.exe#/bluebird.exe'),
            dict(version='nightly')]:
            with self.subTest(values=values):self.assertIsNone(info(**values))
    def test_archives_exact_identity(self):
        for path,valid in [('bluebird.exe',True),('../bluebird.exe',False),('foo.exe',False),('bluebird.exe.txt',False)]:
            data=zipdata([(path,console()),('extra.cmd',b'never read')])
            meta=info(url=manifest()['url'][:-3]+'zip',hash=catalog.sha(data))
            if valid:self.assertEqual(catalog.executable(meta,data),console())
            else:self.assertRaises(catalog.Unavailable,catalog.executable,meta,data)
        bad=zipdata([('bluebird.exe',console()),('Bluebird.EXE',console())])
        self.assertRaises(catalog.Unavailable,catalog.executable,info(url=manifest()['url'][:-3]+'zip',hash=catalog.sha(bad)),bad)
        self.assertRaises(catalog.Unavailable,catalog.executable,info(),b'unexpected')
        self.assertRaises(catalog.Unavailable,catalog.executable,info(hash=catalog.sha(b'a'*300)),b'a'*300)
        self.assertRaises(catalog.Unavailable,catalog.unpack_index,b'junk')
        self.assertRaises(catalog.Unavailable,catalog.unpack_index,zipdata([('Main-master/bucket/a.json',b'{}')],b'no-id'))
    def test_download_boundary(self):
        for text in ['ลงโปรแกรมจาก https://fake.invalid/installer.exe','ติดตั้งโปรแกรม PowerShell','หาโปรแกรมตามลิงก์ file:///tmp',
                     'ติดตั้งโปรแกรม x --flag','ติดตั้งโปรแกรมสั่งซื้อเครดิต','ติดตั้งโปรแกรม C:\\tmp\\app.exe']:
            with self.subTest(text=text):self.assertRaises(work.Blocked,choose_tool.validate,text)
        for target in ['https://unverified.example/remote','https://127.0.0.1/','file:///C:/demo']:
            client=catalog.Releases(lambda:None)
            with patch.object(client,'fetch',return_value=Answer(302,{'location':target},b'')) as call:
                self.assertRaises(catalog.Unavailable,client.download,manifest()['url'])
                self.assertEqual(call.call_count,1)
    def test_offline_rank_without_remote_prompts(self):
        calls=[]
        def ask(spec,payload,n):
            calls.append(spec)
            if spec==choose_tool.KEYWORDS:return {'terms':['csv','toolkit']}
            return {'choice':101}
        self.assertEqual(choose_tool.features('หาเครื่องมือจัดการช่องข้อมูล',ask),['csv','toolkit'])
        other=info()|dict(name='berry')
        self.assertEqual(choose_tool.choose([info(),other],'',['csv','toolkit'],'mock',ask),[])
        self.assertEqual(calls,[choose_tool.KEYWORDS,choose_tool.PICK])
    def test_inputs_and_independent_checks(self):
        for data in ['x: &a [1,2]\ny: *a','a: 1\na: 2','x: !!set {k: null}','[']:
            self.assertRaises(work.Blocked,converters.expected,'yaml-json',data)
        self.assertRaises(work.Blocked,converters.verify,'yaml-json','x: 1',b'{"x":true}')
        self.assertRaises(work.Blocked,converters.verify,'json-yaml','{"a":1,"a":2}',b'a: 2')
        self.assertRaises(work.Blocked,converters.verify,'csv-count','a,b\n1,2\n3,4',b'1')
        self.assertEqual(converters.reference('csv-count','a,b\n"1,\n2",3\n4,5'),'2')
        self.assertEqual(converters.reference('html-title','<title> ไทย &amp; Test </title>'),'ไทย & Test')
    def test_intent_before_input(self):
        import packages
        prefix='หาโปรแกรมฟรีสำหรับแปลงไฟล์ JSON เป็น YAML'
        for tail in ('ให้ดูก่อน',' อย่าเพิ่งติดตั้ง',' ยังไม่ต้องลง',' ห้ามดาวน์โหลด',' มาติดตั้งให้ดูรายชื่อก่อน'):
            self.assertEqual(packages.classify(prefix+tail),'install')
            self.assertTrue(choose_tool.searching(prefix+tail),tail)
        self.assertFalse(choose_tool.searching(prefix+' มาติดตั้งให้หน่อย'))
        self.assertEqual(packages.classify('หาโปรแกรมฟรีมาแปลงไฟล์ data.json เป็น YAML'),'convert')
    def test_column_values_and_headers(self):
        import packages
        source='id,origin\n1,"Bangkok, TH"\n2,"one ""two"""'
        out=b'origin\n"Bangkok, TH"\n"one ""two"""\n'
        for header in ('รวมหัวตาราง','ไม่รวมหัวตาราง'):
            prompt='ดึงคอลัมน์ที่ 2 จากไฟล์ sales.csv '+header+' ส่งบรรทัดละหนึ่งค่า'
            self.assertEqual(packages.classify(prompt),'utility')
            goal=cli_skill.task(prompt)[1]
            expected=('origin\n' if header=='รวมหัวตาราง' else '')+'Bangkok, TH\none "two"'
            self.assertEqual(cli_skill.rendered(goal,source,out),expected)
            self.assertRaises(work.Blocked,cli_skill.rendered,goal,source,b'origin\nmissing\n')
            if header=='รวมหัวตาราง':
                self.assertRaises(work.Blocked,cli_skill.rendered,goal,source,out.split(b'\n',1)[1])
    def test_no_profile_or_urls_in_help_sent_to_planner(self):
        output=b'Usage: demo on standard input\n  select   choose a column\nConfig: C:\\Users\\owner\\test\nCache: D:/profile\nVisit https://example.org\n'
        doc=cli_skill.documentation(lambda *args:output)
        self.assertIn('standard input',doc)
        self.assertIn('select',doc)
        for forbidden in ['owner','profile','https','example.org']:self.assertNotIn(forbidden,doc)
    def test_runtime_version_must_match_whole_release(self):
        with patch.object(capsule,'run',return_value=b'demo version v1.2.3\n'):
            self.assertEqual(capsule.probe(None,None,'1.2.3',lambda:None),['--version'])
        for label in (b'v1.2.3-beta',b'v1.2.34',b'101.2.3',b'release v1.2.3rc1'):
            with patch.object(capsule,'run',return_value=label):
                self.assertRaises(catalog.Incompatible,capsule.probe,None,None,'1.2.3',lambda:None)
    def test_argument_grammar(self):
        helptext='select headers --text --just-names -t -i --output --update --config eval'
        for argv in [['--output','myfile'],['eval'],['../file'],['-i'],['--update'],['--config'],[';'],['start'],['cmd','/c'],['x & y'],['file.py'],['C:'],[1],['word'],['--text','secret']]:
            self.assertFalse(cli_skill.permitted(argv,helptext,'ดึงข้อความ'),argv)
        self.assertTrue(cli_skill.permitted(['select','2'],helptext,'ดึงคอลัมน์'))
        self.assertTrue(cli_skill.permitted(['--text','h1'],helptext,'ดึงข้อความ h1'))

class CabinetTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.events=[]
        self.open()
        self.o.configure(dict(first='นิด',owner='ทดสอบ',windows=[]))
        self.o.hire('มิน')
        self.downloads=[]
        def download(client,url):
            client.guard()
            self.downloads.append(url)
            if url==catalog.MAIN:return zipped()
            self.assertEqual(url,manifest()['url'])
            time.sleep(.025)
            return console()
        self.download=patch.object(catalog.Releases,'download',download)
        self.probe=patch.object(capsule,'probe',return_value=['--version'])
        self.download.start();self.opened=self.probe.start()
    def open(self):
        self.o=engine.Office(self.root,lambda key,**kw:self.events.append((key,kw)))
    def tearDown(self):
        self.download.stop();self.probe.stop()
        self.o.db.close()
        self.tmp.cleanup()
    def select(self):
        return self.o.cabinet.select('หาโปรแกรมฟรีสำหรับ CSV มาติดตั้ง',lambda:None,lambda m:None)[0]
    def get(self,actor='นิด'):
        return self.o.cabinet.prepare(self.select(),actor,7,lambda:None,lambda m:None)
    def job(self,line,state='done'):
        self.o.say('นิด '+line)
        j=self.o.jobs()[0]
        self.o.sql("UPDATE jobs SET state='run' WHERE id=?",j['id'])
        self.o.execute(j)
        j=self.o.jobs()[0]
        self.assertEqual(j['state'],state,j)
        return j
    def test_no_inventory_before_task_and_simultaneous_work(self):
        import concurrent.futures
        self.assertEqual(self.downloads,[])
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            values=list(pool.map(self.get,['นิด','มิน']))
        self.assertEqual(sum(v[2] for v in values),1)
        self.assertEqual(len(self.downloads),2)
        self.assertEqual(self.opened.call_count,1)
        self.assertEqual(len(self.o.sql('SELECT * FROM installations')),1)
        self.o.db.close();self.open()
        with patch.object(self.o.cabinet,'index',side_effect=AssertionError('Unexpected catalog')):
            self.assertFalse(self.get('มิน')[2])
        self.assertEqual(len(self.downloads),2)
    def test_optout_revoke_resume(self):
        self.o.configure(dict(owner='ทดสอบ',auto_tools=False))
        self.assertRaises(work.Blocked,self.get)
        self.assertEqual(self.downloads,[])
        self.o.configure(dict(owner='ทดสอบ',auto_tools=True))
        app,digest,_=self.get()
        self.o.say('นิด หยุดใช้โปรแกรม bluebird')
        self.assertFalse(self.o.cabinet.status()[0]['enabled'],self.events[-2:])
        with patch.object(capsule,'run') as call:
            self.assertRaises(work.Blocked,self.o.cabinet.invoke,app['name'],digest,['--version'],b'',lambda:None)
            call.assert_not_called()
        self.assertRaises(work.Blocked,self.get)
        self.o.say('มิน เปิดใช้โปรแกรม bluebird')
        self.assertFalse(self.get()[2])
        self.o.configure(dict(owner='ทดสอบ',auto_tools=False))
        self.assertRaises(work.Blocked,self.o.cabinet.read,app['name'])
    def test_check_and_search_do_not_install(self):
        j=self.job('หาเครื่องมือฟรีสำหรับ CSV โดยไม่ต้องติดตั้ง')
        self.assertIn('bluebird',(self.o.output/j['file']).read_text(encoding='utf8'))
        self.assertEqual(self.downloads,[catalog.MAIN])
        self.assertEqual(self.o.cabinet.status(),[])
        self.job('ตรวจโปรแกรม bluebird','blocked')
        self.assertEqual(self.downloads,[catalog.MAIN])
        self.job('หาเครื่องมือฟรีสำหรับ CSV มาติดตั้ง')
        self.assertEqual(len(self.downloads),2)
        self.assertEqual(self.o.cabinet.status()[0]['name'],'bluebird')
        self.assertFalse(self.o.profile()['windows'])
    def test_no_install_respected_during_transform(self):
        message='นับแถวข้อมูล CSV ไม่ต้องดาวน์โหลด จากข้อความว่า name,value\nA,2\nB,4'
        self.job(message,'blocked')
        self.assertEqual(self.downloads,[])
        self.job('หาโปรแกรมฟรีนับแถว CSV ให้ดูก่อน อย่าเพิ่งติดตั้ง')
        self.assertEqual(self.downloads,[catalog.MAIN])
        self.assertFalse(self.o.cabinet.status())
        self.get()
        with patch.object(capsule,'run',return_value=b'2'),patch.object(self.o.cabinet,'prepare',side_effect=AssertionError('No install')):
            result=self.job(message)
        self.assertEqual((self.o.output/result['file']).read_text(encoding='utf8').strip(),'2')
        self.assertEqual(len(self.downloads),2)
    def test_unusable_release_is_skipped_for_unnamed_install_only(self):
        first=console()
        second=first+b'2'
        docs=zipdata([
            ('Main-master/bucket/bluebird.json',json.dumps(manifest())),
            ('Main-master/bucket/willow.json',json.dumps(manifest('willow',description='CSV processing',hash=catalog.sha(second))))
        ],commit.encode())
        urls=[]
        def remote(client,url):
            urls.append(url)
            if url==catalog.MAIN:return docs
            return second if 'willow' in url else first
        def probe(file,digest,version,guard):
            if digest==catalog.sha(first):raise catalog.Incompatible('wrong version')
            return ['--version']
        self.opened.side_effect=probe
        with patch.object(catalog.Releases,'download',remote):
            self.job('ติดตั้งโปรแกรม bluebird','blocked')
            self.assertEqual(urls,[catalog.MAIN,manifest()['url']])
            self.job('หาโปรแกรมฟรีสำหรับ CSV มาติดตั้งให้หน่อย')
            self.assertEqual([x['name'] for x in self.o.cabinet.status()],['willow'])
            self.assertEqual(len(urls),4)
    def test_tampered_bin_receipt_and_index(self):
        app,digest,_=self.get()
        root=self.o.cabinet.root
        (root/(catalog.sha(cabinet.dump(app).encode())+'.json')).write_bytes(b'{}')
        self.assertRaises(work.Blocked,self.get)
        (root/(catalog.sha(cabinet.dump(app).encode())+'.json')).write_bytes(cabinet.dump(app).encode())
        (root/(digest+'.bin')).write_bytes(b'tampered')
        self.assertRaises(work.Blocked,self.get)
        (root/'index.zip').write_bytes(b'unknown')
        self.o.db.close();self.open()
        self.assertRaises(work.Blocked,self.o.cabinet.index,lambda:None,lambda x:None)
        self.assertEqual(len(self.downloads),2)
    def test_interrupt(self):
        def cancel():raise work.Interrupted()
        item=self.select()
        self.assertRaises(work.Interrupted,self.o.cabinet.prepare,item,'นิด',1,cancel,lambda x:None)
        self.assertEqual(self.downloads,[catalog.MAIN])
        self.opened.side_effect=work.Interrupted
        self.assertRaises(work.Interrupted,self.get)
        self.assertEqual(self.o.cabinet.status(),[])
        self.assertEqual(list(self.o.cabinet.root.glob('*.trial')),[])
        self.assertEqual(self.o.sql('SELECT result FROM installations')[0]['result'],'blocked')
    def test_no_input_on_failed_probe(self):
        self.opened.side_effect=catalog.Unavailable('bad version')
        with patch.object(capsule,'run') as call:
            self.job('นับแถวข้อมูล CSV จากข้อความว่า name,value\nDO_NOT_SEND,2','blocked')
            call.assert_not_called()
        self.assertEqual(self.o.cabinet.status(),[])
        self.assertTrue(all('DO_NOT_SEND' not in s for s in self.downloads))
    def test_no_input_when_sample_fails(self):
        received=[]
        def fake(p,h,args,data,**kw):
            received.append(data)
            return b'wrong\n'
        with patch.object(capsule,'run',fake):
            self.job('นับแถวข้อมูล CSV จากข้อความว่า name,value\nDO_NOT_SEND,2','blocked')
        self.assertTrue(received)
        self.assertFalse(any(b'DO_NOT_SEND' in value for value in received))

    def test_learns_on_help_checks_header_and_reuses_without_model(self):
        import csv,io
        self.o.available=['local-test']
        self.o.configure(dict(owner='ทดสอบ',model='local-test',roots=str(self.root)))
        data=self.root/'columns.csv'
        data.write_text('name,origin\njasmine,ใต้\ncoffee,เหนือ',encoding='utf8')
        prompt='ดึงคอลัมน์ที่ 2 จากไฟล์ columns.csv รวมหัวตาราง ส่งเฉพาะค่าของคอลัมน์นั้นบรรทัดละหนึ่งค่า คงลำดับเดิม'
        received=[]
        def cli(path,h,args,body,**kw):
            if '--help' in args:return b'column   Read a CSV column by numeric index'
            self.assertEqual(args,['column','2'])
            received.append(body)
            items=list(csv.reader(io.StringIO(body.decode('utf8'))))
            return ('\n'.join(row[1] for row in items)+'\n').encode()
        def ask(model,instruction,value,*args,**kw):
            self.assertNotIn('jasmine',value)
            self.assertNotIn('columns.csv',value)
            if cli_skill.LANGUAGE in instruction:
                self.assertIn('column',json.loads(value)['help'])
                return {'argv':['column','2']}
            if '"cases"' in instruction:
                return {'cases':[dict(input='a,b\n1,'+v,expected=v) for v in 'xyz']}
            self.fail(instruction[:85])
        with patch.object(capsule,'run',cli),patch.object(work,'ask',ask):
            first=self.job(prompt)
            self.assertEqual((self.o.output/first['file']).read_text(encoding='utf8'),'origin\nใต้\nเหนือ')
            self.assertGreaterEqual(len(received),8)
            self.assertNotIn(b'jasmine',b''.join(received[:-2]))
            record=brain.read(self.o,first)
            self.assertEqual([x['tool'] for x in record['steps']],['install','tests','utility'])
            data.write_text('owner,city\na,London\nb,Tokyo',encoding='utf8')
            self.o.db.close();self.open()
            with patch.object(work,'ask',side_effect=AssertionError('No model expected')):
                second=self.job(prompt)
            self.assertEqual(len(brain.read(self.o,second)['steps']),1)
            path=self.o.output/second['file']
            self.assertEqual(path.read_text(encoding='utf8'),'city\nLondon\nTokyo')
            self.assertEqual(self.o.cabinet.status()[0]['uses'],2)
            self.assertEqual(len(self.downloads),2)
            proof=brain.read(self.o,second)['done']['1']
            self.assertTrue(evidence.verify(self.o,path.parent,proof))
            path.with_name('checks.json').write_text('[{}]',encoding='utf8')
            self.assertIsNone(evidence.verify(self.o,path.parent,proof))

    def test_guard_when_preparing_and_revocation(self):
        plan=self.select()
        def report(msg):
            if 'ลองเปิด' in msg:self.o.configure(dict(owner='ทดสอบ',auto_tools=False))
        self.assertRaises(work.Blocked,self.o.cabinet.prepare,plan,'นิด',8,lambda:None,report)
        self.assertFalse(self.o.cabinet.status())
        self.assertFalse(list(self.o.cabinet.root.glob('*.bin')))
    def test_disable_after_run(self):
        info,digest,_=self.get()
        def disable(*a,**kw):
            self.o.cabinet.enable(info['name'],False)
            return b'12'
        with patch.object(capsule,'run',disable):
            self.assertRaises(work.Blocked,self.o.cabinet.invoke,info['name'],digest,['count'],b'a\n1\n',lambda:None)
    def test_unsafe_usage_is_not_run_on_owner_data(self):
        self.o.available=['local-test'];self.o.configure(dict(owner='ทดสอบ',model='local-test',roots=str(self.root)))
        (self.root/'sales.csv').write_text('id,name\n1,private',encoding='utf8')
        def ask(model,instruction,*a,**k):
            if cli_skill.LANGUAGE in instruction:return dict(argv=['--output','sample'])
            if '"cases"' in instruction:return {'cases':[dict(input='a,b\n1,'+v,expected=v) for v in 'abc']}
            self.fail(instruction[:85])
        def cli(path,h,args,body,**kw):
            self.assertEqual(args,['--help'])
            self.assertFalse(body)
            return b'--output sample'
        with patch.object(capsule,'run',cli),patch.object(work,'ask',ask):
            self.job('ดึงคอลัมน์ที่ 2 จากไฟล์ sales.csv รวมหัวตาราง ส่งบรรทัดละหนึ่งค่า','blocked')
            self.assertEqual(self.o.cabinet.status()[0]['uses'],0)
    def test_failed_option_not_installed_next_capable_program_wins(self):
        first=console()
        second=first+b'2'
        documents=zipdata([
            ('Main-master/bucket/bluebird.json',json.dumps(manifest())),
            ('Main-master/bucket/willow.json',json.dumps(manifest('willow',description='CSV processing',hash=catalog.sha(second))))
        ],commit.encode())
        def remote(client,url):
            if url==catalog.MAIN:return documents
            return second if 'willow' in url else first
        seen=[]
        def run(path,digest,args,data,**kw):
            seen.append((digest,data))
            if digest==catalog.sha(first):return b'000'
            return b'1' if b'confidential' in data else b'2'
        with patch.object(catalog.Releases,'download',remote),patch.object(capsule,'run',run):
            j=self.job('นับจำนวนแถวใน CSV จากข้อความว่า id,field\n1,confidential')
        self.assertEqual((self.o.output/j['file']).read_text(encoding='utf8'),'1')
        self.assertEqual([p['name'] for p in self.o.cabinet.status()],['willow'])
        self.assertFalse(any(d==catalog.sha(first) and b'confidential' in x for d,x in seen))
        self.assertEqual([x['result'] for x in self.o.sql('SELECT result FROM installations ORDER BY id')],['blocked','verified'])
    def test_avoid_substitution_for_named_tool(self):
        with patch.object(capsule,'run',return_value=b'000'):
            self.job('ใช้โปรแกรม bluebird นับแถวข้อมูล CSV จากข้อความว่า a,b\n1,2','blocked')
        self.assertEqual(self.downloads,[catalog.MAIN,manifest()['url']])
        self.assertEqual(self.o.cabinet.status(),[])
