"""Discover GUI application paths registered machine-wide. Never run command lines or protocol handlers."""
import ctypes as c,ctypes.wintypes as w,os,re
from pathlib import Path
import projects,native_setup as setup,winrepo as repo,work

SKIP=re.compile(r'(?i)remote|admin|powershell|command|browser|chrome|edge|firefox|opera|iexplore|mcp|server|sync|onedrive|cloud|copilot|license|agent|outlook|mail|teams|login|pass|auth|terminal|taskmgr|control|cmd|config|debug|script|regedit|setup|installer|install|toolbox|update|helper|launcher|mainten|service|info$|diag|security|shell|driver|protect|wab|tabtip|acrodist|officeclick|access$|skype|mso|share|vsto|send|upload|download|sdk|runtime|java|python|node|ruby|crash|unins')
def registered():
    if os.name!='nt':return {}
    import winreg
    result={}
    folders={Path(os.environ[k]) for k in ('ProgramFiles','ProgramFiles(x86)','ProgramW6432') if os.environ.get(k)}
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths',0,winreg.KEY_READ|winreg.KEY_WOW64_64KEY) as root:
            for i in range(min(300,winreg.QueryInfoKey(root)[0])):
                try:
                    key=winreg.EnumKey(root,i)
                    if not re.fullmatch(r'(?i)[a-z][a-z0-9_ -]{1,40}\.exe',key) or SKIP.search(key[:-4]):continue
                    with winreg.OpenKey(root,key) as item:
                        raw,t=winreg.QueryValueEx(item,None)
                    if t not in (winreg.REG_SZ,winreg.REG_EXPAND_SZ):continue
                    path=Path(os.path.expandvars(raw).strip('"'))
                    if (path.name.lower()!=key.lower() or '..' in path.parts or not any(path.is_relative_to(f) for f in folders)
                        or not path.is_file() or not projects.safe(path)):continue
                    result[path.stem]=path
                except (OSError,ValueError):continue
    except OSError:pass
    return result

def pid_path(pid):
    k=c.WinDLL('kernel32')
    k.OpenProcess.restype=w.HANDLE
    handle=k.OpenProcess(0x1000,False,pid)
    if not handle:return None
    try:
        text=c.create_unicode_buffer(4096)
        if k.QueryFullProcessImageNameW(w.HANDLE(handle),0,text,c.byref(w.DWORD(4096))):return Path(text.value)
    finally:k.CloseHandle(w.HANDLE(handle))

class Attached:
    def __init__(self,pid,path):self.pid,self.path=pid,path
    def poll(self):return None if pid_path(self.pid)==self.path else 1

def eligible(u,h):
    rect=w.RECT()
    cls=c.create_unicode_buffer(160)
    return (u.IsWindowVisible(h) and not u.GetWindow(h,4) and u.GetWindowTextLengthW(h)>0
            and u.GetClientRect(h,c.byref(rect)) and rect.right>=32 and rect.bottom>=32
            and u.GetClassNameW(h,cls,160) and 'InputIndicator' not in cls.value
            and cls.value not in ('UAC Input Indicator','ComboLBox','tooltips_class32'))

def existing(path):
    u=c.WinDLL('user32')
    u.GetWindow.restype=w.HWND
    found=[]
    @c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    def check(h,_):
        pid=w.DWORD()
        if eligible(u,h) and u.GetWindowThreadProcessId(h,c.byref(pid)) and pid_path(pid.value)==path:
            found.append(pid.value)
        return True
    u.EnumWindows(check,0)
    if len(found)>1:raise work.Blocked('โปรแกรมนี้เปิดอยู่หลายหน้าต่าง จึงยังไม่เลือกแทน')
    if found:return Attached(found[0],path)

def verify(name,path):
    from pefile import PE,PEFormatError
    if registered().get(name)!=path:raise work.Blocked('ตำแหน่งแอปที่ลงทะเบียนไว้เปลี่ยนไป')
    try:
        with PE(str(path),fast_load=True) as exe:
            if exe.OPTIONAL_HEADER.Subsystem!=2 or exe.FILE_HEADER.Characteristics&0x2000:raise work.Blocked('แอปนี้ไม่มีหน้าต่างสำหรับใช้งาน')
    except PEFormatError:raise work.Blocked('อ่านข้อมูลแอปไม่ได้')
    digest=repo.filehash(path)
    with setup.locked_file(path,digest):setup.signature(path)
    return path,digest
