"""Offline validation only. check_office89.py live runs the real desktop job."""
import sys,tempfile,unittest,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import office_pilot as p,packages,winrepo

class OfficeTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)

    def test_explicit_screen(self):
        for app in ['Excel','Word','เวิร์ด','เอ็กเซล','xlsx','docx']:
            self.assertTrue(p.requested('มองทั้งจอ ทำงานใน '+app))
            self.assertFalse(p.requested('สร้างไฟล์ '+app))
        self.assertFalse(p.requested('มองทั้งจอ คำนวณ 10 บวก 5'))

    def test_input(self):
        self.assertEqual(p.validate('Excel',dict(cell='C2',rows=[['A',25],['B','=sum(D2:D2)']])),
            ('C2',[['A','25'],['B','=SUM(D2:D2)']]))
        self.assertEqual(p.validate('Word',dict(cell='page',rows=['หัวข้อ','Body'])),('page',[['หัวข้อ'],['Body']]))

    def test_reject(self):
        for v in ['=WEBSERVICE("x")','@m','+1',' =1+2','=SUM(B1:C1)','=SUM(A1:A2)','=SUM(A2:A1)','www.site.org','item\tvalue','a\nb','',True,None,{}]:
            with self.subTest(v=v),self.assertRaises(p.Stop):p.validate('Excel',dict(cell='A1',rows=[['x'],[v]]))
        for cell,rows in [('A0',[['x']]),('H2',[[1,2]]),('A20',[[1],[2]]),('B1',[])]:
            with self.assertRaises(p.Stop):p.validate('Excel',dict(cell=cell,rows=rows))
        with self.assertRaises(p.Stop):p.validate('Word',dict(cell='page',rows=['a'*301]))

    def test_blank_is_new_and_empty(self):
        a,b=[p.blank(self.root,'Excel') for _ in range(2)]
        self.assertNotEqual(a,b)
        self.assertEqual(p.table(a),{})
        self.assertFalse(packages.word_text(p.blank(self.root,'Word')).strip())

    def test_saved_result(self):
        lib=packages.bundled('xlsx',Path(packages.__file__).with_name('bundled'),lambda:None)
        path=self.root/'sample.xlsx'
        with lib.Workbook(str(path)) as book:
            sheet=book.add_worksheet()
            sheet.write('B2',42)
            sheet.write_formula('B3','=SUM(B2:B2)',None,43)
        with self.assertRaises(p.Stop):p.verify_file('Excel',path,'B2',[['42'],['=SUM(B2:B2)']])
        with self.assertRaises(p.Stop):p.verify_file('Excel',path,'B2',[['43']])
        self.assertEqual(p.verify_file('Excel',path,'B2',[['42']])['B2']['value'],'42')

    def test_verify_doc_and_stale_file(self):
        path=self.root/'report.docx'
        path.write_bytes(packages.docx('A\nB'))
        p.verify_file('Word',path,'page',[['A'],['B']])
        with self.assertRaises(p.Stop):p.verify_file('Word',path,'page',[['A']])
        facts={'Word':(path,winrepo.filehash(path))}
        with zipfile.ZipFile(p.result_zip(self.root,facts)) as z:
            self.assertEqual(z.read('Word.docx'),path.read_bytes())
        path.write_bytes(packages.docx('changed'))
        with self.assertRaises(p.Stop):p.result_zip(self.root,facts)

    def test_no_duplicate_and_no_scheduled_input(self):
        from unittest.mock import Mock
        t=Mock(model='local',brief='มองทั้งจอ ใช้ Excel และ Word',j=dict(id=6,rev=2))
        for denied in ['desktop-attempt/6/2','pilot-scheduled/6']:
            t.o.get.side_effect=lambda key:key==denied
            with self.assertRaises(p.Stop):p.run(t,'staff',self.root)
            t.ask.assert_not_called()

    def test_no_input_when_disabled(self):
        from unittest.mock import Mock
        t=Mock(model='local',brief='มองทั้งจอ ใช้ Excel และ Word',j=dict(id=6,rev=2))
        t.o.get.return_value=None
        for k in ['desktop_input','window_vision','desktop_control']:
            t.o.profile.return_value={k:False}
            with self.assertRaises(p.Stop):p.run(t,'staff',self.root)
            t.ask.assert_not_called()

    def test_no_existing_document(self):
        from unittest.mock import Mock
        t=Mock(model='local',brief='มองทั้งจอ แก้ไฟล์ Excel เดิม',j=dict(id=6,rev=2))
        t.o.get.return_value=None
        with self.assertRaisesRegex(p.Stop,'เอกสารใหม่'):p.run(t,'staff',self.root)
        t.ask.assert_not_called()

    def test_only_offer_executable_actions(self):
        import json
        after_sheet=p.instructions(['open Word','inspect Excel'])
        self.assertNotIn('"finish"',after_sheet)
        self.assertNotIn('"write"',after_sheet)
        self.assertIn(json.dumps(dict(action='open',app='Word')),after_sheet)
        self.assertIn('"finish"',p.instructions(['finish']))
        self.assertNotIn('SUM',p.instructions(['write Word']))

    def test_archive_preview(self):
        import engine
        from unittest.mock import Mock
        w=self.root/'memo.docx'
        w.write_bytes(packages.docx('A new report'))
        sheet=p.blank(self.root,'Excel')
        archive=p.result_zip(self.root,{name:(path,winrepo.filehash(path)) for name,path in [('Excel',sheet),('Word',w)]})
        o=Mock(output=self.root)
        job=dict(file=archive.name,id=1,state='done',staff='worker')
        for mode in [True,False]:
            engine.Office.preview(o,job,board=mode)
            self.assertIn('A new report',o.emit.call_args.kwargs['body'])
            self.assertIn('Excel.xlsx',o.emit.call_args.kwargs['body'])
        with zipfile.ZipFile(archive,'w') as z:z.writestr('../Word.docx',w.read_bytes())
        with self.assertRaises(p.Stop):p.preview(archive)
