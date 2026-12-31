"""Obtain shared offline speech resources from upstream, with pinned per-file hashes."""
from pathlib import Path
from urllib.request import urlopen
import hashlib,json,shutil,tarfile,tempfile

root=Path(__file__).resolve().parent
expected=json.loads((root/'speech-assets.json').read_text())
base='https://github.com/k2-fsa/sherpa-onnx/releases/download/'
direct={'speaker.onnx':'speaker-recongition-models/3dspeaker_speech_campplus_sv_zh-cn_16k-common.onnx',
        'vad.onnx':'asr-models/silero_vad.onnx'}

def valid(path):
    if not path.is_file():return False
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()==expected[path.name]

def ensure(dest):
    dest.mkdir(exist_ok=True)
    def install(name,stream):
        path=dest/name
        if valid(path):return
        print('Checking',name,flush=True)
        with tempfile.TemporaryDirectory(dir=dest) as tmp:
            item=Path(tmp)/name
            with item.open('wb') as f:shutil.copyfileobj(stream,f)
            if not valid(item):raise ValueError('Unexpected speech model '+name)
            item.replace(path)

    for name,source in direct.items():
        if valid(dest/name):continue
        with urlopen(base+source,timeout=120) as stream:install(name,stream)
    if not all(valid(dest/n) for n in expected):
        print('Downloading multilingual Whisper small from sherpa-onnx',flush=True)
        with urlopen(base+'asr-models/sherpa-onnx-whisper-small.tar.bz2',timeout=180) as stream,tarfile.open(fileobj=stream,mode='r|bz2') as archive:
            for entry in archive:
                name=Path(entry.name).name
                if entry.isfile() and name in expected and entry.size<300_000_000:
                    with archive.extractfile(entry) as src:install(name,src)
                if all((dest/n).exists() for n in expected) and all(valid(dest/n) for n in expected):break
    if not all(valid(dest/n) for n in expected):raise ValueError('Speech files missing or incompatible')
    print('All five speech model files verified.')
