import unittest,tempfile,threading,sys,socket
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from urllib.parse import urlsplit,parse_qs
from http.client import HTTPConnection
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine,sites,internet,webdesk,brain

FORM='<html lang="th"><head><meta charset="utf-8"><title>ฟอร์มบริษัท</title></head><body><form action="/inbox" method="POST"><label>หัวข้อ <input name="topic"></label><button>บันทึก</button></form></body></html>'
ENTRY=dict(name='สตูดิโอ',url='https://studio.example.org/form',who='มิน',endpoint='https://studio.example.org/inbox',button='บันทึก',success='รับข้อมูลแล้ว')
class TestPage(BaseHTTPRequestHandler):
    def log_message(self,*args,**kw):pass
    def html(self,page,status=200):
        self.send_response(status)
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(page.encode('utf8'))
    def do_GET(self):
        if self.path=='/form':self.html(self.server.page)
        elif self.path=='/script':self.html('<meta charset="utf-8"><h1>เริ่ม</h1><script>document.querySelector("h1").textContent="พร้อมแล้ว";fetch("/evil",{method:"POST",body:"fake"})</script>')
        else:self.html('ไม่พบ',404)
    def do_POST(self):
        fields=parse_qs(self.rfile.read(int(self.headers.get('Content-Length',0))).decode())
        self.server.posts.append((self.path,fields))
        self.html(self.server.after)
class SiteUnit(unittest.TestCase):
    def test_bad_url(self):
        for url in ('http://example.org','https://localhost','https://a.test.local/','https://127.0.0.1/',
                  'https://example.org:8443','https://example.org/../','https://example.org/?access_token=a',
                  'https://a@x.org','https://example.org/checkout','https://test.org/back%2fnext','file:///test',
                  'https://example.org\\bad'):
            with self.subTest(url=url),self.assertRaises(internet.WebError):internet.canonical(url)
    def test_dns(self):
        for ip in ('10.1.2.3','::1','169.254.169.254','192.168.1.1','127.0.0.1','fe80::1','224.0.0.1','100.64.1.1'):
            with patch.object(socket,'getaddrinfo',return_value=[(0,0,0,'',('93.184.216.34',443)),(0,0,0,'',(ip,443))]):
                with self.assertRaises(internet.WebError):internet.public('example.org')
    def test_redirect_and_mime(self):
        net=internet.PublicHTTPS(lambda:None)
        with patch.object(net,'fetch',return_value=internet.Answer(302,{'location':'https://other.org/page'},b'')):
            with self.assertRaises(internet.WebError):net.open('https://example.org')
        with patch.object(net,'fetch',return_value=internet.Answer(200,{'content-type':'application/octet-stream'},b'bin')):
            with self.assertRaises(internet.WebError):sites.simple(net,'https://example.org')
    def test_sites(self):
        self.assertEqual(sites.clean_sites([ENTRY],['มิน'])[0]['who'],'มิน')
        for mode in (dict(endpoint='https://other.org/'),dict(who='บอส'),dict(button='ซื้อ'),dict(success='')):
            with self.assertRaises(internet.WebError):sites.clean_sites([ENTRY|mode],['มิน'])
        self.assertFalse(sites.classify('ทำเว็บไซต์ร้านกาแฟ',{}))
        self.assertEqual(sites.actions('เข้าเว็บสตูดิโอ กรอกช่องหัวข้อว่า ประชุมทีม แล้วกดส่ง'),[('field',('หัวข้อ','ประชุมทีม')),('send',True)])
        self.assertFalse(sites.send_requested('กรอกช่องหัวข้อว่า รายงาน ห้ามกดส่งแบบฟอร์ม'))
        self.assertEqual(sites.actions('ค้นหา pathlib ในเว็บไพทอน'),[('search','pathlib')])
        self.assertEqual(sites.actions('เปิดเว็บไพทอน เปิดเมนู Downloads'),[('link','Downloads')])

class BrowserTests(unittest.TestCase):
    """Only in test: a real HTTP server on a random local port replaces the pinned Internet transport."""
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),TestPage)
        cls.th=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.th.start()
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.th.join()
    def setUp(self):
        self.server.page=FORM
        self.server.posts=[]
        self.server.after='<meta charset="utf-8"><h1>รับข้อมูลแล้ว</h1>'
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.events=[]
        self.root=Path(temp.name)
        self.office()
        self.addCleanup(lambda:self.o.db.close())
        self.o.configure(dict(owner='ผู้ทดสอบ',first='มิน'))
        self.o.hire('บอส')
        self.o.configure(dict(owner='ผู้ทดสอบ',sites=[ENTRY,dict(name='สคริปต์',url='https://studio.example.org/script',scripted=True)]))
        server=self.server
        def fetch(net,url,method='GET',body=None,headers=None):
            net.guard()
            if urlsplit(url).hostname!='studio.example.org':raise AssertionError('network leakage')
            conn=HTTPConnection('127.0.0.1',server.server_port,timeout=5)
            try:
                conn.request(method,urlsplit(url).path,body,headers or {})
                result=conn.getresponse()
                return internet.Answer(result.status,dict((k.lower(),v) for k,v in result.getheaders()),result.read())
            finally:conn.close()
        mock=patch.object(internet.PublicHTTPS,'fetch',fetch)
        mock.start();self.addCleanup(mock.stop)
    def office(self):
        self.o=engine.Office(self.root,lambda e,**kw:self.events.append((e,kw)))
    def job(self,request,state='done'):
        self.o.say(request)
        j=self.o.jobs()[0]
        self.o.sql("UPDATE jobs SET state='run' WHERE id=?",j['id'])
        self.o.execute(j)
        j=self.o.jobs()[0]
        self.assertEqual(j['state'],state,j)
        return self.o.output/j['file'] if j['file'] else None
    def test_fill_only(self):
        f=self.job('มิน เปิดเว็บสตูดิโอ กรอกช่องหัวข้อว่า ประชุมทีม ยังไม่ต้องส่ง')
        self.assertEqual(self.server.posts,[])
        self.assertIn('ยังไม่ส่งแบบฟอร์ม',f.read_text(encoding='utf8'))
        self.assertEqual(self.o.get('last_form')['endpoint'],ENTRY['endpoint'])
        self.o.say('มิน ดูฟอร์ม')
        self.assertTrue(any(v.get('kind')=='image' for e,v in self.events if e=='preview'))
    def test_delegation_and_receipt(self):
        self.job('บอส เปิดเว็บสตูดิโอ กรอกช่องหัวข้อว่า ข่าว แล้วกดส่ง','blocked')
        self.assertEqual(self.server.posts,[])
        result=self.job('ทุกคน เปิดเว็บสตูดิโอ กรอกช่องหัวข้อว่า ประชุมทีม แล้วกดส่ง')
        self.assertIn('รับข้อมูลแล้ว',result.read_text(encoding='utf8'))
        self.assertEqual(self.server.posts,[('/inbox',{'topic':['ประชุมทีม']})])
        self.assertEqual(self.o.sql('SELECT * FROM sends')[0]['detail'],'confirmed')
        j=self.o.jobs()[0]
        d=brain.read(self.o,j);d['done']={}
        self.o.set(brain.slot(j),d)
        self.o.sql("UPDATE jobs SET state='run' WHERE id=?",j['id']);self.o.execute(j)
        self.assertEqual(self.o.jobs()[0]['state'],'done')
        self.assertEqual(len(self.server.posts),1)
    def test_uncertain_then_restart(self):
        self.server.after='No proof'
        self.job('มิน เปิดเว็บสตูดิโอ กรอกช่องหัวข้อว่า งาน แล้วกดส่ง','blocked')
        self.assertEqual(self.o.sql('SELECT * FROM sends')[0]['detail'],'unknown')
        self.o.db.close();self.office()
        j=self.o.jobs()[0]
        self.o.sql("UPDATE jobs SET state='run' WHERE id=?",j['id'])
        self.o.execute(j)
        self.assertEqual(len(self.server.posts),1)
        self.assertEqual(self.o.jobs()[0]['state'],'blocked')
    def test_negative_or_quoted_instructions_are_not_submissions(self):
        for line in ['ยังไม่ต้องกดส่ง','อย่าเพิ่งกดส่ง','ขอดูก่อน แล้วกดส่ง','รอเรายืนยันก่อนกดส่ง','ห้าม กด ส่ง','แล้วกดส่งได้ไหม','แล้วกดส่ง ถ้าฉันบอก']:
            self.assertFalse(sites.send_requested('กรอกช่องหัวข้อว่า ชา '+line),line)
        self.job('มิน เปิดเว็บสตูดิโอ กรอกช่องหัวข้อว่า ขนม ยังไม่ต้องกดส่ง')
        self.job('มิน เปิดเว็บสตูดิโอ กรอกช่องหัวข้อว่า “ประชุมแล้วกดส่ง”')
        self.assertFalse(self.server.posts)
    def test_explicit_follow_up_bound_to_exact_preview(self):
        self.job('มิน เปิดเว็บสตูดิโอ กรอกช่องหัวข้อว่า ประชุมวันจันทร์ ยังไม่ส่ง')
        self.o.say('มิน ส่งฟอร์มที่เพิ่งดู')
        self.assertEqual(len(self.o.jobs()),1)
        self.o.say('มิน ดูฟอร์ม')
        self.o.say('บอส ส่งฟอร์มที่เพิ่งดู')
        self.assertEqual(len(self.o.jobs()),1)
        self.job('มิน ส่งฟอร์มที่เพิ่งดู')
        self.assertEqual(self.server.posts,[('/inbox',{'topic':['ประชุมวันจันทร์']})])
        self.o.say('มิน ดูฟอร์มงานที่ 1')
        self.o.say('มิน ส่งฟอร์มที่เพิ่งดู')
        self.assertEqual(len(self.o.jobs()),2)
        self.assertEqual(len(self.server.posts),1)
    def test_changed_field_not_sent_after_preview(self):
        self.job('มิน เปิดเว็บสตูดิโอ กรอกช่องหัวข้อว่า ขนม ยังไม่ส่ง')
        self.o.say('มิน ดูฟอร์ม')
        self.server.page=FORM.replace('name="topic"','name="newtopic"')
        self.job('มิน ส่งฟอร์มที่เพิ่งดู','blocked')
        self.assertFalse(self.server.posts)
        self.assertFalse(self.o.sql('SELECT 1 FROM sends'))
    def test_select_and_text(self):
        self.server.page=FORM.replace('<button>', '<label>หมวด <select name="section"><option value="1">ข่าว</option><option value="2">กิจกรรม</option></select></label><button>')
        self.job('มิน เปิดเว็บสตูดิโอ กรอกช่องหัวข้อว่า ประชุมทีม แล้วเลือกช่องหมวดเป็น กิจกรรม แล้วกดส่ง')
        self.assertEqual(self.server.posts,[('/inbox',{'topic':['ประชุมทีม'],'section':['2']})])
    def test_surprise_default_not_forwarded(self):
        self.server.page=FORM.replace('<button>', '<input type="checkbox" checked name="notify" value="yes"><button>')
        self.job('มิน เปิดเว็บสตูดิโอ กรอกช่องหัวข้อว่า ทีม แล้วกดส่ง','blocked')
        self.assertFalse(self.server.posts)
        self.assertFalse(self.o.sql('SELECT 1 FROM sends'))
    def test_wrong_action(self):
        self.server.page=FORM.replace('/inbox','/outbox')
        self.job('มิน เปิดเว็บสตูดิโอ กรอกช่องหัวข้อว่า ข่าว แล้วกดส่ง','blocked')
        self.assertEqual(self.server.posts,[])
    def test_separate_sign_in_profile(self):
        # Simulated owner session in a disposable browser. No real user profile or external network.
        from playwright.sync_api import sync_playwright
        o=self.o;url=ENTRY['url']
        o.configure(dict(owner='ผู้ทดสอบ',sites=[ENTRY|{'session':True}]))
        with o.profiles.access(url,lambda:None) as folder,sync_playwright() as pw:
            ctx=pw.chromium.launch_persistent_context(str(folder),headless=True,executable_path=webdesk.browser_path(),
                   args=['--disable-background-networking','--host-resolver-rules=MAP * ~NOTFOUND'])
            import time
            ctx.add_cookies([{'url':url,'name':'demo','value':'active','expires':time.time()+3600}])
            ctx.close()
        def page(net,dest,method='GET',body=None,headers=None):
            data='member page' if (headers or {}).get('cookie')=='demo=active' else 'public page'
            return internet.Answer(200,{'content-type':'text/html'},('<p>'+data+'</p>').encode())
        with patch.object(internet.PublicHTTPS,'fetch',page):
            first=self.job('มิน เปิดเว็บสตูดิโอ')
            self.assertIn('member page',first.read_text(encoding='utf8'))
            self.assertNotIn('demo=active',first.read_text(encoding='utf8'))
            o.configure(dict(owner='ผู้ทดสอบ',sites=[ENTRY]))
            second=self.job('มิน จับภาพหน้าเว็บสตูดิโอ')
            self.assertIn('public page',second.read_text(encoding='utf8'))
    def test_dynamic_blocks_automatic_post(self):
        f=self.job('มิน เปิดเว็บสคริปต์')
        self.assertIn('พร้อมแล้ว',f.read_text(encoding='utf8'))
        self.assertEqual(self.server.posts,[])
if __name__=='__main__':unittest.main()
