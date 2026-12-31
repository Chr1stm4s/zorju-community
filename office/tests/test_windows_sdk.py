"""No network or host modifications."""
from pathlib import Path
import tempfile,zipfile,unittest
from unittest.mock import patch
import sys,json,os
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import windows_sdk as sdk,winrepo

class WindowsSdk(unittest.TestCase):
    def test_unknown_language_uses_data_only(self):
        item={'version':'4.5','license':'MIT','architecture':{'64bit':dict(url='https://vendor.example/tool.zip',hash='b'*64)},
              'extract_dir':'tool','post_install':'never','installer':{'script':'never'}}
        with patch.object(sdk,'fetch',return_value=json.dumps(item)) as get:
            version,parts=sdk.releases('example',lambda:None)
            self.assertEqual(version,'4.5')
            self.assertEqual(parts,[('https://vendor.example/tool.zip','b'*64,'zip','tool')])
            self.assertEqual(get.call_count,1)
            for bad in ['a/../b','../x','-h','http:link']:
                with self.assertRaises(winrepo.Ineligible):sdk.releases(bad,lambda:None)
            self.assertEqual(get.call_count,1)
            for field in [dict(hash=''),dict(url='https://vendor.example/program.exe')]:
                item['architecture']['64bit'].update(field)
                get.return_value=json.dumps(item)
                with self.assertRaises(winrepo.Ineligible):sdk.releases('example',lambda:None)
    def test_archive_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'kit';root.mkdir()
            for bad in ['../x','bin/../../file','bin/d:bad','../bin/target','bin\\..\\x']:
                archive=Path(tmp)/'fake.zip'
                with zipfile.ZipFile(archive,'w') as z:z.writestr('kit/'+bad,b'x')
                with self.assertRaises(winrepo.Ineligible):sdk.unpack(archive,root,'zip','kit',lambda:None)
                self.assertFalse((Path(tmp)/'x').exists())
    @unittest.skipUnless(os.name=='nt','Windows file metadata')
    def test_changed_sdk(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);exe=root/'tool.exe';exe.write_bytes(b'first')
            info={'inventory':sdk.inventory(root)}
            sdk.verify(root,info)
            exe.write_bytes(b'different')
            with self.assertRaises(winrepo.Ineligible):sdk.verify(root,info)
    @unittest.skipUnless(os.name=='nt','Windows file metadata')
    def test_sdk_examples_are_data_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'src').mkdir()
            example=root/'src/source.alt'
            example.write_text('stream.copy(os.stdout, os.stdin)\n// unrelated private text\n')
            with patch.object(sdk,'current',return_value=(root,dict(inventory=sdk.inventory(root)))):
                self.assertEqual(sdk.stream_examples('alt',lambda:None),['stream.copy(os.stdout, os.stdin)'])
                example.write_text('changed')
                with self.assertRaises(winrepo.Ineligible):sdk.stream_examples('alt',lambda:None)
    def test_download_checks_url_and_digest_first(self):
        with patch.object(sdk.internet,'public',side_effect=AssertionError()):
            for url,digest in [('http://example.org/bad','a'*64),('https://test@bad.example/ok','a'*64),('https://example.org/file','')]:
                with self.assertRaises(winrepo.Ineligible):sdk.fetch(url,lambda:None,Path('unused'),digest)
