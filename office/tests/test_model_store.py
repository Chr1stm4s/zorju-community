import io,sys,threading,unittest
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import model_store as store
import work

class LocalModels(unittest.TestCase):
    def advice(self,ram,video,threads=8,free=30,local=(),setup=False):
        spec=dict(ram=ram,vram=video,threads=threads,free=free)
        return store.recommend(spec,local,setup)['recommended']

    def test_hardware(self):
        self.assertEqual(self.advice(8,0),'qwen3.5:0.8b')
        self.assertEqual(self.advice(12,0),'qwen3.5:2b')
        self.assertEqual(self.advice(16,8),'qwen3.5:4b')
        self.assertEqual(self.advice(32,16),'qwen3.5:9b')
        self.assertEqual(self.advice(4,12),'')
        self.assertEqual(self.advice(12,0,threads=2),'qwen3.5:0.8b')

    def test_disk_and_installed(self):
        self.assertEqual(self.advice(32,16,free=7),'qwen3.5:4b')
        self.assertEqual(self.advice(32,16,free=7,setup=True),'')
        self.assertEqual(self.advice(32,16,free=0,local=['qwen3.5:9b']),'qwen3.5:9b')

    def test_no_install_without_explicit_choice(self):
        with patch.object(store,'running',return_value=False),patch.object(store,'local_exe',return_value=None),patch.object(store,'urlopen') as request:
            with self.assertRaises(work.Blocked):store.prepare_runtime(Mock(),Mock(),False)
            request.assert_not_called()

    def test_fixed_catalog(self):
        with patch.object(work.http,'open') as request:
            for name in ('evil:latest',None,{},'https://example.org'):
                with self.assertRaises(work.Blocked):store.pull(name,Mock(),Mock())
            request.assert_not_called()

    def test_remote_exclusion(self):
        with patch.object(work,'api',return_value={'models':[dict(name='text:3b',remote_host='remote'),dict(name='light',remote_model='a'),dict(name='local:4b')]}):
            self.assertEqual(work.models(),['local:4b'])

    def test_success_requires_final_inventory_and_completion(self):
        name='qwen3.5:4b'
        for data,models in [(b'{"status":"success"}',[]),(b'{"status":"waiting"}',[name]),(b'{"error":"failed"}',[])]:
            with patch.object(work.http,'open',return_value=io.BytesIO(data)),patch.object(work,'models',return_value=models):
                with self.assertRaises(work.Blocked):store.pull(name,Mock(),Mock())

    def test_progress_and_cancel(self):
        data=b'{"total":1000,"completed":100}\n{"status":"success"}'
        name='qwen3.5:4b'
        update=Mock()
        with patch.object(work.http,'open',return_value=io.BytesIO(data)) as call,patch.object(work,'models',return_value=[name]):
            store.pull(name,update,Mock())
            self.assertEqual(call.call_args.args[0].full_url,work.OLLAMA+'/api/pull')
            self.assertEqual(update.call_args.args[1],10)
        with patch.object(work.http,'open',return_value=io.BytesIO(data)),self.assertRaises(work.Blocked):
            store.pull(name,Mock(),Mock(side_effect=work.Blocked('cancelled')))

    def test_existing_download_avoids_network(self):
        fake=Mock(stop=threading.Event(),lock=threading.RLock())
        m=store.Manager(fake);m.lock.acquire()
        with patch.object(work,'models',return_value=['qwen3.5:9b']),patch.object(store,'running',return_value=True),patch.object(store,'pull') as pull:
            m.install('qwen3.5:9b',False)
            pull.assert_not_called()
        fake.emit.assert_called_with('download',name='qwen3.5:9b',done=True)
        self.assertFalse(m.lock.locked())

    def test_wrong_vendor(self):
        with patch.object(store.native_setup,'signature',return_value={'signer':'O=Not Ollama Inc., C=US'}):
            with self.assertRaises(work.Blocked):store.verify_vendor('unused')
