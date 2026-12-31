"""Offline input. Only accepted utterances leave this module. No PCM on disk."""
import os, sys, queue, threading, time
from pathlib import Path
import numpy as np
import sherpa_onnx as so

ROOT = Path(__file__).resolve().parent
MODELS = (Path(sys.executable).parent if getattr(sys,'frozen',False) else ROOT) / "models"
RATE = 16000

def unit(v):
    v = np.asarray(v, dtype=np.float32)
    return v / max(float(np.linalg.norm(v)), 1e-9)

def clean_command(text,names=''):
    """Remove exact whole-utterance echoes. Preserve repeated words inside the owner's data."""
    import re
    line=text.strip()
    known=tuple([v for v in names.split() if v]+['ทุกคน','ซอร์จู','Zorju'])
    if line.startswith(known):
        for n in range(6,1,-1):
            m=re.fullmatch(r'(.{6,}?)' + r'(?:[ ,.!?]*\1){'+str(n-1)+'}[ .!?]*',line,flags=re.S)
            if m:
                line=m[1].rstrip(' .!?')
                break
    return line

class Speech:
    def __init__(self):
        self.extractor = so.SpeakerEmbeddingExtractor(so.SpeakerEmbeddingExtractorConfig(
            model=str(MODELS/'speaker.onnx'), num_threads=2, debug=False, provider='cpu'))
        self.rec = None
        self.helper = None
        self.names = ''
        self.tried = False

    def local(self,x):
        import subprocess,base64,json
        if not self.tried:
            self.tried=True
            root=Path.home()/'.cache/huggingface/hub/models--Vinxscribe--biodatlab-whisper-th-large-v3-faster/snapshots'
            model=next(root.glob('*/model.bin'),None)
            python=Path(os.environ.get('LOCALAPPDATA',''))/'Programs/Python/Python313/python.exe'
            worker=ROOT/'thai_local.py'
            if model and python.is_file() and worker.is_file() and (python.parent/'Lib/site-packages/faster_whisper').is_dir():
                opts=dict(stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                          text=True,encoding='utf8',creationflags=subprocess.CREATE_NO_WINDOW)
                env=os.environ.copy()
                env['HF_HUB_OFFLINE']='1'
                env['PYINSTALLER_RESET_ENVIRONMENT']='1'
                self.helper=subprocess.Popen([str(python),'-I','-u','-X','utf8',str(worker),str(model.parent)],env=env,**opts)
        if not self.helper or self.helper.poll() is not None:return None
        self.helper.stdin.write(json.dumps(dict(pcm=base64.b64encode(x.tobytes()).decode(),names=self.names))+'\n')
        self.helper.stdin.flush()
        value=self.helper.stdout.readline()
        return json.loads(value) if value else None

    def vector(self, x):
        stream = self.extractor.create_stream()
        stream.accept_waveform(sample_rate=RATE, waveform=x)
        stream.input_finished()
        if not self.extractor.is_ready(stream):
            raise ValueError("เสียงสั้นเกินไป")
        return unit(self.extractor.compute(stream))

    def transcribe(self, x):
        try:
            answer=self.local(x)
            if answer is not None:return clean_command(answer,self.names)
        except (OSError,ValueError): pass
        if self.rec is None:
            p = str(MODELS / 'small-')
            self.rec = so.OfflineRecognizer.from_whisper(
                encoder=p+'encoder.int8.onnx', decoder=p+'decoder.int8.onnx',
                tokens=p+'tokens.txt', language="th", num_threads=min(5, os.cpu_count() or 2),
                provider='cpu')
        st = self.rec.create_stream()
        st.set_option("max_tokens_per_second", "24")
        st.accept_waveform(RATE, x)
        self.rec.decode_stream(st)
        return clean_command(st.result.text,self.names)

    def accepts(self, x, reference):
        if len(x) < 0.52 * RATE or not reference:
            return False
        # Also reject speaker switches within a longer utterance.
        windows = [x]
        if len(x) > 2.8 * RATE:
            windows += [x[:2*RATE], x[-2*RATE:]]
        return all(float(np.dot(self.vector(w), unit(reference))) >= 0.48 for w in windows)

PROMPTS = ["ฉันเป็นเจ้าของออฟฟิศนี้ วันนี้อยากทำงานกับทุกคน",
           "ช่วยทำหนังสั้นเรื่องแมวสีส้มเดินทางไปดวงจันทร์",
           "ถ้างานเสร็จแล้ว เอามาให้ดูก่อนนะ ขอบคุณมาก"]
class Listener:
    def __init__(self, send, receive, get, save):
        self.send, self.receive, self.get, self.save = send, receive, get, save
        self.stop = threading.Event()
        self.pause_until = 0
        self.speaking = False
        self.locked = False
        self.enrolling = False
        self.samples = []
        self.generation = 0
        self.level = 'off'
        self.thread = threading.Thread(target=self.run, daemon=True)

    def status(self, state, note=''):
        if state != self.level or note:
            self.level = state
            self.send('voice', mode=state, text=note)

    def enroll(self, active):
        self.generation += 1
        self.samples = []
        self.enrolling = active
        self.pause_until = time.monotonic()+.4
        if active:
            self.send('enroll', text='อ่านออกเสียง 1/3 · '+PROMPTS[0])

    def enabled(self):
        return not self.locked and (self.enrolling or (self.get('profile',{}).get('mic') and self.get('voice')))

    def run(self):
        speech = None
        while not self.stop.is_set():
            if not self.enabled():
                self.status('off')
                self.stop.wait(.25)
                continue
            try:
                import sounddevice as sd
                if speech is None:
                    speech = Speech()
                cfg = so.VadModelConfig()
                cfg.silero_vad.model = str(MODELS/'vad.onnx')
                cfg.silero_vad.min_silence_duration = .68
                cfg.silero_vad.min_speech_duration = .22
                cfg.silero_vad.max_speech_duration = 19
                vad = so.VoiceActivityDetector(cfg, buffer_size_in_seconds=35)
                chunks = queue.Queue(maxsize=160)
                def feed(data,frames,tm,status):
                    if not self.speaking and time.monotonic() > self.pause_until and not chunks.full():
                        chunks.put((data[:,0].copy(), self.generation))
                with sd.InputStream(channels=1, dtype='float32', samplerate=RATE, blocksize=512, callback=feed):
                    self.status('enroll' if self.enrolling else 'ready')
                    last_gen = self.generation
                    while self.enabled() and not self.stop.is_set():
                        if last_gen != self.generation:
                            last_gen = self.generation
                            vad.reset()
                            self.status('enroll' if self.enrolling else 'ready')
                        try:
                            chunk, gen = chunks.get(timeout=.25)
                        except queue.Empty:
                            continue
                        if gen != self.generation or self.speaking:
                            continue
                        vad.accept_waveform(chunk)
                        if vad.empty():
                            continue
                        x = np.array(vad.front.samples, dtype=np.float32)
                        vad.pop()
                        if self.enrolling:
                            if len(x) < RATE * 1.5:
                                self.send("enroll",text="ลองพูดให้จบประโยคอีกครั้ง · "+PROMPTS[len(self.samples)])
                                continue
                            vec = speech.vector(x)
                            if gen != self.generation:
                                continue
                            if self.samples and min(np.dot(vec,v) for v in self.samples)<.43:
                                self.send("enroll", text="เสียงต่างจากครั้งแรก ลองใหม่ · "+PROMPTS[len(self.samples)])
                                continue
                            self.samples.append(vec)
                            i = len(self.samples)
                            if i < 3:
                                self.send('enroll', text=f'อ่านออกเสียง {i+1}/3 · '+PROMPTS[i])
                            else:
                                self.save('voice', unit(np.mean(self.samples,axis=0)).tolist())
                                self.enroll(False)
                                self.send('enroll', text='ลงทะเบียนเสียงแล้ว', done=True)
                            continue
                        if not speech.accepts(x, self.get('voice')):
                            continue
                        self.status('decoding')
                        speech.names = self.get('names','')+' '+self.get('hints','')
                        line = speech.transcribe(x)
                        if gen == self.generation and not self.speaking and self.enabled() and line:
                            self.receive(line)
                        self.status('ready')
            except Exception as e:
                print("audio:",repr(e),file=sys.stderr,flush=True)
                self.status('error','ไมโครโฟนยังไม่พร้อม ตรวจอุปกรณ์รับเสียงและสิทธิ์ Windows')
                self.stop.wait(6)
