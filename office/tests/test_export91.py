"""Offline validation. check_export91.py separately exercises real input and real disk writes."""
import io,sys,unittest,zipfile,tempfile
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pypdf import PdfWriter
import studio,file_exports as files

class Exports(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)

    def test_intent(self):
        self.assertEqual(files.formats('แสดง PowerPoint'),[])
        self.assertEqual(files.formats('พิมพ์ “เซฟเป็น PDF”'),[])
        self.assertEqual(files.formats('เซฟเป็น PowerPoint กับ PDF และ PPTX'),['pptx','pdf'])
        self.assertEqual(files.formats('save as PNG and export jpg'),['png','jpg'])
        self.assertEqual(files.content('พิมพ์ "Save" แล้วเซฟเป็น TXT'),'พิมพ์ "Save"')
        for text in ['ส่งออก exe','save as PDF and .bat','เซฟเป็น PDF ที่ C:\\temp','อย่าเซฟเป็น TXT',
                     'ไม่ต้องบันทึก PDF','บันทึกทับ PDF แทนที่','save as ../a.pdf']:
            with self.assertRaises(files.Stop,msg=text):files.formats(text)

    def test_new_destination_only(self):
        target=files.destination(self.root,'pdf')
        target.write_bytes(b'original')
        for stem in [target.stem,'../another','bad','Zorju-1234567890xy']:
            with self.assertRaises(files.Stop):files.destination(self.root,'pdf',stem)
        self.assertEqual(target.read_bytes(),b'original')
        with self.assertRaises(files.Stop):files.destination(self.root,'ps1')

    def test_valid_templates(self):
        content={k+str(i):'ภาษาไทย <&> '+str(i) for i in range(1,7) for k in ('title','line','note')}
        for brand in [True,False]:
            path=studio.render(self.root,content,brand)
            self.assertEqual(files.verify('pptx',path.read_bytes()),6)
            with zipfile.ZipFile(path) as z:
                for i in range(1,7):
                    xml=z.read('ppt/slides/slide%d.xml'%i)
                    self.assertIn('&lt;&amp;&gt;'.encode(),xml)
                    self.assertNotIn(b'@@',xml)
                    self.assertNotIn(b'@@',z.read('ppt/notesSlides/notesSlide%d.xml'%i))

    def test_missing_or_wrong_facts(self):
        with self.assertRaises(files.Stop):studio.validate({'slides':[]},True)
        with self.assertRaises(files.Stop):studio.validate_page(4,dict(title='โกโก้',line='286 จาก 999',note='ผิด'),True)
        with self.assertRaises(files.Stop):studio.validate_page(5,dict(title='คลิป',line='@@note1@@',note='ผิด'),True)

    def test_pdf_and_delivery(self):
        doc=PdfWriter()
        doc.add_blank_page(width=960,height=540)
        buffer=io.BytesIO()
        doc.write(buffer)
        data=buffer.getvalue()
        self.assertEqual(files.verify('pdf',data),1)
        for bad in [b'MZ',data[:-25],b'%PDF-\nstartxref\n0\n%%EOF']:
            with self.assertRaises(files.Stop):files.verify('pdf',bad)
        path=files.destination(self.root,'pdf')
        path.write_bytes(data)
        result={'pdf':(path,dict(bytes=len(data),sha256=files.digest(data),pages=1))}
        self.assertEqual(files.collect(self.root,result),path)
        with self.assertRaises(files.Stop):files.collect(self.root,dict(result,pptx=(None,dict(pages=6))))
        path.write_bytes(b'X'+data[1:])
        with self.assertRaises(files.Stop):files.collect(self.root,result)

    def test_never_act_if_model_cannot_verify(self):
        team=Mock()
        for decision in [dict(ready=False),dict(ready=True,method='Ctrl+S')]:
            team.ask.return_value=decision
            with self.assertRaises(files.Stop):files.decide(team,'pilot',Mock(),dict(detail='image'),'editor',['pdf'])

    def test_no_wrong_process_or_interrupted_input(self):
        desk=Mock(hwnd=1)
        proc=Mock(pid=2)
        proc.poll.return_value=None
        with patch('pilot_catalog.pid_path',return_value='other'),self.assertRaises(files.Stop):
            files.save(desk,(proc,'app','sha'),{},self.root,'txt','F12',Mock(),'Zorju-0123456789ab')
        desk.act.assert_not_called()
        desk.check.side_effect=files.Stop('changed focus')
        with self.assertRaises(files.Stop):
            files.save(desk,(proc,'app','sha'),{},self.root,'txt','F12',Mock(),'Zorju-0123456789ab')
        desk.act.assert_not_called()
