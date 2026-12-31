"""Exercise first launch at desktop and compact sizes with a private empty profile."""
from pathlib import Path
from playwright.sync_api import sync_playwright
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from functools import partial
import sys,threading,tempfile
here=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(here))
import engine

class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args):pass

def check(browser,url,size):
    with tempfile.TemporaryDirectory() as path:
        events=[];errors=[]
        o=engine.Office(Path(path),lambda kind,**kw:events.append(dict(event=kind,**kw)))
        page=browser.new_page(viewport=size)
        try:
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.add_init_script("""window.chrome=window.chrome||{};window.requests=[];
                chrome.webview={postMessage:s=>requests.push(JSON.parse(s)),
                addEventListener:(_,cb)=>window.deliver=data=>cb({data})};""")
            page.goto(url)
            page.wait_for_function("()=>typeof deliver==='function'")
            def flush():
                for event in events:page.evaluate('e=>window.deliver(e)',event)
                events.clear()
            o.dispatch(dict(op='hello'));flush()
            page.wait_for_selector('#welcome[open]')
            assert page.locator('.label').count()==0
            page.fill('#newOffice','ออฟฟิศตัวอย่าง')
            page.click('#forward')
            page.fill('#newName','มิน')
            for i in range(3):
                assert page.locator('#welcome').evaluate('p=>p.scrollWidth<=p.clientWidth+1')
                page.click('#forward')
            o.dispatch(page.evaluate("requests.find(r=>r.op==='recruit')"));flush()
            page.click('#settings')
            page.locator('#owner').fill('เพื่อน')
            page.locator('#intro').fill('ชอบไอเดียใหม่ ๆ และทำงานเป็นทีม')
            assert page.locator('#prefs').evaluate('p=>p.scrollWidth<=p.clientWidth+1')
            page.wait_for_timeout(850)
            page.screenshot(path=here/'build'/('welcome-'+str(size['width'])+'.png'))
            page.locator('#enroll').click()
            assert page.evaluate('requests.at(-1).op')=='enroll'
            page.evaluate("deliver({event:'enroll',done:true,text:'ลงทะเบียนเสียงแล้ว'})")
            page.locator('#setup button[type=submit]').click()
            config=page.evaluate("requests.find(r=>r.op==='configure')")
            assert config['mic'] and config['office']=='ออฟฟิศตัวอย่าง'
            assert not config['windows'] and not config['portable'] and not config['install']
            assert config['desktop_control'] and config['window_vision'] and config['desktop_input']
            assert config['parallel']=='auto' and config['web_read'] and config['auto_tools'] and config['windows_auto']
            o.dispatch(config);flush()
            assert len(o.people())==1
            o.say('มิน รับพนักงานชื่อบอส ถนัดตรวจข้อมูล')
            flush()
            assert [p['name'] for p in o.people()]==['มิน','บอส']
            if size['width']>1000:
                page.locator('#settings').click()
                page.locator('#teamSettings > summary').click()
                assert page.locator('#autoTools').is_checked()
                assert page.locator('#windowsAuto').is_checked()
                page.locator('#autoTools').uncheck()
                assert page.locator('#windowsAuto').is_disabled()
                page.locator('#autoTools').check()
                assert page.locator('#windowsAuto').is_enabled()
                page.locator('#windowsAuto').uncheck()
                assert page.locator('#desktopControl').is_disabled()
                assert page.locator('#windowVision').is_disabled()
                assert page.locator('#autoTools').is_checked()
                page.locator('#windowsAuto').check()
                assert page.locator('#windowVision').is_checked()
                page.locator('#desktopControl').uncheck()
                assert page.locator('#windowVision').is_disabled()
                page.locator('#desktopControl').check()
                assert page.locator('#windowVision').is_enabled()
                page.locator('#windowVision').uncheck()
                assert page.locator('#desktopInput').is_disabled()
                page.locator('#windowVision').check()
                assert page.locator('#desktopInput').is_enabled()
                assert not page.locator('#pandoc').is_visible()
                assert not page.locator('#pandoc').is_checked()
                page.locator('#teamSettings').evaluate("el=>el.scrollIntoView({block:'center'})")
                page.wait_for_timeout(450)
                page.screenshot(path=here/'build/permissions-default.png')
                page.locator('#teamSettings > summary').click()
                page.locator('#webSettings summary').click()
                page.locator('#addSite').click()
                page.locator('[name=name]').fill('ตัวอย่าง')
                page.locator('[name=url]').fill('https://example.org/')
                assert not page.locator('[name=who]').input_value()
                page.locator('#webSettings').evaluate("el=>el.scrollIntoView({block:'center'})")
                page.wait_for_timeout(450)
                page.screenshot(path=here/'build/web-default.png')
            assert not errors,errors
            print(size,'saved and hired; auto Windows ready with legacy grants off')
        finally:o.db.close();page.close()

if __name__=='__main__':
    srv=ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=str(here/'ui')))
    threading.Thread(target=srv.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            b=pw.chromium.launch(executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe',headless=True,args=['--enable-unsafe-swiftshader'])
            for w,h in ((1324,830),(835,610)):
                check(b,'http://127.0.0.1:%s/'%srv.server_port,dict(width=w,height=h))
            b.close()
    finally:srv.shutdown();srv.server_close()
