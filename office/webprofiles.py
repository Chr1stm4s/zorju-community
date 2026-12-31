"""Per-site Edge profiles. Sign-in is always an explicit action by the owner in Settings."""
from contextlib import contextmanager
import hashlib,threading,time
from urllib.parse import urlsplit
from pathlib import Path
import internet,projects,webdesk,work

class Profiles:
    def __init__(self,o):
        self.o=o
        self.root=o.root/'SiteProfiles'
        self.active=set()
        self.gate=threading.Condition()
    def folder(self,url):
        host=urlsplit(internet.canonical(url)).hostname
        folder=self.root/hashlib.sha256(host.encode('ascii')).hexdigest()[:26]
        for p in (self.root,folder):
            if p.is_symlink() or (p.exists() and not projects.safe(p)):
                raise internet.WebError('ตำแหน่งบัญชีเว็บไซต์ไม่ถูกต้อง')
        folder.mkdir(parents=True,exist_ok=True)
        return folder
    @contextmanager
    def access(self,url,check,wait=True):
        folder=self.folder(url)
        with self.gate:
            while folder in self.active:
                check()
                if not wait:raise internet.WebError('มีคนกำลังใช้บัญชีเว็บไซต์นี้อยู่')
                self.gate.wait(.35)
            self.active.add(folder)
        try:
            check()
            yield folder
        finally:
            with self.gate:
                self.active.remove(folder)
                self.gate.notify_all()
    def login(self,url):
        if not self.o.profile().get('web_read',True) or not any(s['url']==url and s.get('session')
                for s in self.o.profile().get('sites',[])):
            return self.o.reply('บันทึกเว็บไซต์และเปิดบัญชีแยกในตั้งค่าก่อน',remember=False)
        if self.o.voices and self.o.voices.locked:return
        threading.Thread(target=self._login,args=(url,),daemon=True,name='site-sign-in').start()
    def _login(self,url):
        from playwright.sync_api import sync_playwright,Error
        root=internet.canonical(url)
        def check():
            if self.o.stop.is_set() or not self.o.profile().get('web_read') or not any(
                    s.get('session') and s.get('url')==url for s in self.o.profile().get('sites',[])):
                raise work.Interrupted()
        try:
            internet.public(urlsplit(root).hostname)
            with self.access(root,check,False) as folder, sync_playwright() as pw:
                self.o.reply('เข้าสู่ระบบในหน้าต่างบัญชีแยก แล้วปิดหน้าต่างนั้นเมื่อเสร็จ',False,remember=False)
                # Owner operates a normal, separate window. No automation of sign-in fields,
                # importing cookies, copying credentials or reading account data here.
                ctx=pw.chromium.launch_persistent_context(str(folder),executable_path=webdesk.browser_path(),
                        headless=False,accept_downloads=False,chromium_sandbox=True,permissions=[],no_viewport=True,
                        args=['--disable-sync','--disable-extensions','--no-first-run','--disable-background-networking'])
                try:
                    page=ctx.pages[0] if ctx.pages else ctx.new_page()
                    page.goto(root,wait_until='commit')
                    while ctx.pages:
                        check()
                        try:ctx.pages[0].wait_for_timeout(500)
                        except Error:
                            if not ctx.pages:break
                finally:
                    try:ctx.close()
                    except Error:pass
            self.o.reply('ปิดหน้าต่างบัญชีแยกแล้ว ลองสั่งให้อ่านเว็บที่ตั้งไว้',False,remember=False)
        except work.Interrupted:pass
        except internet.WebError as exc:self.o.reply(str(exc),remember=False)
        except Exception:self.o.reply('ปิดหน้าต่างบัญชีแยกแล้ว หากยังไม่เสร็จ เปิดจากตั้งค่าอีกครั้ง',False,remember=False)
