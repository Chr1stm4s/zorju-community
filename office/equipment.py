"""Fixed, operator-enabled dependency installation. No model-supplied commands."""
import os,shutil,subprocess
from pathlib import Path
import work

def ready():
    return all(shutil.which(n) for n in ('ffmpeg','ffprobe'))

def find():
    if ready():return True
    local=Path(os.environ.get('LOCALAPPDATA',str(Path.home())))
    packages=local/'Microsoft/WinGet/Packages'
    for exe in packages.glob('Gyan.FFmpeg_*/ffmpeg-*/bin/ffmpeg.exe'):
        if exe.is_file() and exe.with_name('ffprobe.exe').is_file():
            os.environ['PATH']=str(exe.parent)+os.pathsep+os.environ.get('PATH','')
            return ready()
    return False

def media(allowed,progress):
    if not find():
        if not allowed:raise work.Blocked('ยังขาด FFmpeg เปิดสิทธิ์ติดตั้งในตั้งค่าแล้วบอกให้ทำต่อ')
        manager=Path(os.environ.get('LOCALAPPDATA',''))/'Microsoft/WindowsApps/winget.exe'
        if not manager.is_file():raise work.Blocked('ไม่พบตัวจัดการแอปของ Windows สำหรับติดตั้ง FFmpeg')
        progress('กำลังติดตั้ง FFmpeg ฟรีสำหรับผู้ใช้ Windows คนนี้')
        try:
            subprocess.run([str(manager),'install','--exact','--id','Gyan.FFmpeg','--source','winget','--scope','user',
                            '--silent','--disable-interactivity','--accept-source-agreements','--accept-package-agreements'],
                           check=True,timeout=600,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                           creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except (OSError,subprocess.SubprocessError) as exc:
            raise work.Blocked('ติดตั้ง FFmpeg ไม่สำเร็จ ยังไม่ได้เริ่มสร้างสื่อ') from exc
        if not find():raise work.Blocked('ยังเปิด FFmpeg ไม่ได้ ลองเปิดโปรแกรมใหม่')
    for tool in ('ffmpeg','ffprobe'):
        output=work.run([shutil.which(tool),'-version'])
        if not output.startswith(tool.encode() + b' version'):raise work.Blocked('ผลตรวจ FFmpeg ไม่ผ่าน')
