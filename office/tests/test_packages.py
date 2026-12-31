import tempfile,sys,threading,time,unittest,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine,packages,work

class AppTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.o=engine.Office(self.root,lambda *a,**kw:None)
        self.addCleanup(self.o.db.close)
        self.files=self.root/'source';self.files.mkdir()
        self.o.configure(dict(first='มิน',owner='ผู้ทดสอบ',roots=str(self.files)))
        self.o.hire('บอส')
    def job(self,brief,state='done'):
        before=len(self.o.jobs())
        self.o.say('มิน '+brief)
        self.assertGreater(len(self.o.jobs()),before)
        j=self.o.jobs()[0]
        self.o.sql("UPDATE jobs SET state='run' WHERE id=?",j['id'])
        self.o.execute(j)
        x=self.o.jobs()[0]
        self.assertEqual(x['state'],state,x)
        return self.o.output/x['file'] if x['file'] else None
    def test_no_assumed_permission(self):
        self.o.configure(dict(owner='ผู้ทดสอบ',install=True,windows=['untrusted'],auto_tools=False))
        with patch.object(packages,'registered',return_value=None),patch.object(packages,'manage') as run:
            self.job('ติดตั้งโปรแกรม jq บน Windows','blocked')
            self.job('ติดตั้งโปรแกรม Pandoc','blocked')
            self.job('ติดตั้งโปรแกรมตามลิงก์ https://untrusted.example.org/exe','blocked')
            run.assert_not_called()
    def test_windows_command_and_postcheck(self):
        self.o.configure(dict(owner='ผู้ทดสอบ',windows=['pandoc']))
        with patch.object(packages,'registered',side_effect=[None,Path('pandoc.exe')]),patch.object(packages,'manager',return_value='winget.exe'),patch.object(packages.subprocess,'run') as run,patch.object(packages,'version',return_value='pandoc 3') as check:
            p=self.job('ติดตั้งโปรแกรม Pandoc บน Windows')
            cmd=run.call_args.args[0]
            self.assertEqual(cmd[cmd.index('--id')+1],'JohnMacFarlane.Pandoc')
            for flag in ('--exact','--source','--scope','user','--no-upgrade','--silent','--disable-interactivity'):self.assertIn(flag,cmd)
            self.assertNotIn('shell',run.call_args.kwargs)
            check.assert_called_once()
            self.assertIn('pandoc 3',p.read_text(encoding='utf8'))
        with patch.object(packages,'registered',return_value=None),patch.object(packages,'manage'):
            self.job('ติดตั้งโปรแกรม Pandoc','blocked')
            self.assertEqual(self.o.rack.status()[0]['result'],'blocked')
    def test_concurrent_install_dedup(self):
        self.o.configure(dict(owner='ผู้ทดสอบ',windows=['rg']))
        installed=threading.Event();results=[]
        def manage(args):time.sleep(.15);installed.set()
        def find(key):return 'rg.exe' if installed.is_set() else None
        def go():results.append(self.o.rack.get('rg','มิน',0,lambda t:None,lambda:None))
        with patch.object(packages,'registered',find),patch.object(packages,'manage',side_effect=manage) as run,patch.object(packages,'version',return_value='ripgrep 16'):
            workers=[threading.Thread(target=go) for i in range(2)]
            for t in workers:t.start()
            for t in workers:t.join(2)
            self.assertEqual(len(results),2)
            run.assert_called_once()
    def test_builtin_private_install_tamper(self):
        img=self.job('สร้างคิวอาร์จากข้อความว่า สวัสดี')
        self.assertTrue(img.read_bytes().startswith(b'\x89PNG'))
        binary=self.o.rack.root/'qr'/packages.WHEEL
        self.assertTrue(binary.exists())
        binary.write_bytes(b'changed')
        self.job('สร้างคิวอาร์จากข้อความว่า ทดสอบ','blocked')
    def test_json_search_word_offline(self):
        (self.files/'demo.json').write_bytes(b'{"price":7,"count":2}')
        (self.files/'name.txt').write_text('hello\nmy product',encoding='utf8')
        with patch.object(packages,'registered',return_value=None),patch.object(packages,'manage') as manage:
            data=self.job('จัดรูปแบบ JSON จากไฟล์ demo.json')
            self.assertEqual(list(json.loads(data.read_bytes())),['count','price'])
            path=self.job('สร้างไฟล์ Word จากข้อความว่า สินค้า & ของ <ใหม่>')
            self.assertEqual(packages.word_text(path),'สินค้า & ของ <ใหม่>')
            matches=self.job('ค้นคำในไฟล์ hello')
            self.assertIn('name.txt',matches.read_text(encoding='utf8'))
            manage.assert_not_called()
    def test_qr_is_independently_decoded(self):
        for text in ('รหัส-007 🌼','00000023','ABCD-987','https://example.org/?ref=ABC'):
            path=self.job('สร้างคิวอาร์จากข้อความว่า '+text)
            self.assertTrue(packages.verify_qr(path,text)['ok'])
            with self.assertRaises(packages.PackageError):packages.verify_qr(path,text+'9')
        path.write_bytes(b'\x89PNG\r\n\x1a\n')
        with self.assertRaises(packages.PackageError):packages.verify_qr(path,'ABC')
if __name__=='__main__':unittest.main()
