"""Optional CPU recognizer on workstations with an existing Thai Whisper snapshot."""
import base64, json, sys
import numpy as np
from faster_whisper import WhisperModel

def run(model_path):
    recognizer=WhisperModel(model_path,device='cpu',compute_type='int8',cpu_threads=6,local_files_only=True)
    for message in sys.stdin:
        request=json.loads(message)
        samples=np.frombuffer(base64.b64decode(request['pcm']),np.float32).copy()
        hint='ออฟฟิศซอร์จู พนักงานชื่อ '+request['names']+' รับพนักงานชื่อ จดว่า ทำงานต่อ เขียนเรื่องสั้น ช่วยทำหนัง ขอดูงาน ตอนนี้งานถึงไหนแล้ว นัดประชุม วันพรุ่งนี้ คิวอาร์โค้ด ตาราง Excel ไฟล์เวิร์ด สร้างเครื่องมือ รวมเป็นชุดเดียว โปรแกรมฟรี นับบรรทัดโค้ด คำนวณผลรวม กำลังสอง เลือกภาษา Python JavaScript SQL Lua คอลัมน์ CSV ไฟล์ JSON แปลงเป็น YAML'
        segments,_=recognizer.transcribe(samples,language='th',beam_size=2,temperature=0,
            initial_prompt=hint,condition_on_previous_text=False)
        print(json.dumps(''.join(s.text for s in segments).strip()),flush=True)

if __name__=='__main__': run(sys.argv[1])
