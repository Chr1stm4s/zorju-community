import sys,unittest,tempfile,zipfile
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine,sheets,packages,internet,brain,work

class Sheets(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.events=[]
        self.o=engine.Office(self.root,lambda e,**v:self.events.append((e,v)))
        self.addCleanup(self.o.db.close)
        self.source=self.root/'data'
        self.source.mkdir()
        self.o.configure(dict(first='มิน',owner='ทดสอบ',roots=str(self.source)))
        self.o.hire('บอส','คำนวณตาราง')
    def job(self,line,state='done'):
        self.o.say('มิน '+line)
        j=self.o.jobs()[0]
        self.o.sql("UPDATE jobs SET state='run' WHERE id=?",j['id'])
        self.o.execute(j)
        job=self.o.jobs()[0]
        self.assertEqual(job['state'],state,job)
        return self.o.output/job['file'] if job['file'] else None
    def test_private_install_and_preserve_data(self):
        (self.source/'parts.csv').write_text('รหัส,ราคา,ชื่อ\n001,01.0,=1+2\nxyz,10,https://example.org\n',encoding='utf8')
        with patch.object(packages,'manage') as run:
            p=self.job('ทำไฟล์ Excel จากไฟล์ parts.csv')
            run.assert_not_called()
        self.assertIn(['001','01.0','=1+2'],sheets.open_book(p)[0])
        self.assertIn(['xyz','10','https://example.org'],sheets.open_book(p)[0])
        self.o.say('มิน ขอดูงาน')
        self.assertTrue(any(e=='preview' and v.get('kind')=='csv' and '001' in v['body'] for e,v in self.events))
        wheel=self.o.rack.root/'xlsx'/packages.BOOK
        self.assertTrue(packages.verified(wheel,packages.BOOK_HASH))
        wheel.write_bytes(b'other')
        self.job('ทำไฟล์ Excel จากไฟล์ parts.csv','blocked')
    def test_live_dom_two_sheets_and_hidden_rows(self):
        html="""<meta charset='utf-8'><title>สินค้า</title>
         <table><tr><th>รหัส</th><th>สินค้า</th></tr><tr><td rowspan=2>0007</td><td>ชา</td></tr>
          <tr><td>=1+1</td></tr><tr hidden><td>HIDE</td><td>NO</td></tr></table>
         <table><caption>ชุดที่สอง</caption><tr><th colspan=2>ทดสอบ</th></tr>
          <tr><td>อีกชุด</td><td>10</td></tr></table>"""
        page=internet.Answer(200,{'content-type':'text/html'},html.encode())
        with patch.object(internet.PublicHTTPS,'fetch',return_value=page):
            p=self.job('ดึงตารางจากเว็บ example.org แล้วทำไฟล์ Excel')
        tabs=sheets.open_book(p)
        self.assertEqual(len(tabs),2)
        self.assertEqual(tabs[0][3:],[['รหัส','สินค้า'],['0007','ชา'],['0007','=1+1']])
        self.assertEqual(tabs[1][3],['ทดสอบ','ทดสอบ'])
        self.assertTrue(all(t[1][0]=='https://example.org/' for t in tabs))
        self.assertEqual([s['tool'] for s in brain.read(self.o,self.o.jobs()[0])['steps']],['browse','sheet'])
    def test_empty_site_does_not_invent(self):
        page=internet.Answer(200,{'content-type':'text/html'},b'<title>Hello</title><p>No rows here</p>')
        with patch.object(internet.PublicHTTPS,'fetch',return_value=page):
            self.job('ดึงตารางจากเว็บ example.org ให้เป็นไฟล์ Excel','blocked')
        self.assertFalse(list(self.o.output.rglob('*.xlsx')))
    def test_check_only_never_installs_windows_if_private_found(self):
        self.o.configure(dict(owner='ทดสอบ',windows=['jq']))
        private=self.o.rack.root/'jq'
        private.mkdir(exist_ok=True,parents=True)
        (private/'jq.exe').write_bytes(b'test')
        with patch.object(packages,'registered',return_value=None),patch.object(packages,'manage') as run:
            self.job('ตรวจโปรแกรม jq บน Windows','blocked')
            run.assert_not_called()
if __name__=='__main__':unittest.main()
