# Contributing to Zorju

ยินดีรับข้อเสนอและ Pull Request ทั้งภาษาไทยและภาษาอังกฤษ เริ่มจาก README เพื่อสร้างโปรแกรมบน Windows แล้วเลือกแก้ส่วนที่สนใจ

| ส่วน | ไฟล์เริ่มต้น |
| --- | --- |
| ฉากและตัวละคร 3D | `office/ui/room.js` |
| ชุดประจำวัน แสง อากาศ และจัดห้อง | `office/ui/wardrobe.js`, `office/ui/climate.js`, `office/ui/layout.js` |
| Workshop และการจัดเก็บ | [รายละเอียด](workshop/README.md), `office/ui/workshop.js`, `office/life.py` |
| แบบห้อง ตัวละคร และการจับคู่คำ | `office/ui/styles.js`, `office/atelier.py` |
| สร้างออฟฟิศและพนักงาน | `office/ui/creator.js`, `office/ui/creator.css` |
| แนะนำและดาวน์โหลดโมเดล | `office/model_store.py`, `office/ui/models.js` |
| ตัวติดตั้ง Windows | `setup/Setup.cs`, `setup/Install.cs`, `setup/package.ps1` |
| ข้อมูลในเครื่องและคำสั่ง | `office/engine.py` |
| ทีมและสมอง | `office/brain.py`, `office/work.py` |
| เสียง | `office/voice.py` |
| โปรแกรม Windows | `desktop/Program.cs`, `office/OfficeHost.cs` |

### ทดสอบหลังสร้างโปรแกรม

```powershell
office/build/env/Scripts/python.exe -X utf8 -m unittest discover -s office/tests
office/build/env/Scripts/python.exe -X utf8 office/tests/check_creator.py
```

การตรวจหน้าจอใช้ Microsoft Edge แบบ headless และโปรไฟล์ชั่วคราว ดูภาพผลลัพธ์ใน `office/build/onboarding` การทดสอบบางชุดต้องมี Chrome และเครื่องมือ Windows เพิ่มเติม หากแก้การทำงานบนหน้าจอ ให้บอกว่าโปรแกรมใดผ่านการลองจริงและส่วนไหนเป็นการจำลอง

ส่งการเปลี่ยนแปลงพร้อมวิธีทดสอบ หลีกเลี่ยงการแนบฐานข้อมูล เสียง รหัสผ่าน ภาพหน้าจอส่วนตัว หรือไฟล์งานจริงของผู้ใช้ คงการประมวลผลในเครื่องโดยไม่ต้องมีบัญชีไว้เสมอ

หากพบปัญหาที่อาจเปิดเผยข้อมูล ให้ใช้ช่องรายงานช่องโหว่แบบส่วนตัวของ GitHub เมื่อเปิดให้ใช้ หลีกเลี่ยงการนำข้อมูลส่วนตัวลง issue สาธารณะ
