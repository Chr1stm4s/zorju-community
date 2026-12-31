"""Isolated Edge/Chrome tab. Only the pinned, filtered transport may use the network."""
from __future__ import annotations
import os,re,time
from pathlib import Path
from urllib.parse import parse_qsl,urlsplit,urljoin
from internet import canonical,same,WebError
import work,forms

PRIVATE=r'password|credit.?card|otp|api.?key|access.?token|รหัสผ่าน|รหัสบัตร|บัตรเครดิต|ยืนยันตัวตน|รหัสลับ|secret|cvv|ชำระ|โอนเงิน|ซื้อ|จ่ายเงิน|pay now|subscribe|place order|ถอนเงิน|ลบบัญชี|delete|remove account'
def browser_path():
    for base,app in [('ProgramFiles(x86)','Microsoft/Edge'),('ProgramFiles','Microsoft/Edge'),('ProgramFiles','Google/Chrome'),
                     ('ProgramFiles(x86)','Google/Chrome'),('LOCALAPPDATA','Google/Chrome')]:
        root=os.environ.get(base,'')
        if root:
            path=Path(root)/app/'Application'/('msedge.exe' if 'Edge' in app else 'chrome.exe')
            if path.is_file():return str(path)
    raise WebError('ยังไม่พบ Edge หรือ Chrome บนเครื่องนี้')

def compact(s):return ' '.join(str(s).split())

def exact(v):return re.compile('^'+r'\s+'.join(re.escape(i) for i in v.split())+'$',re.I)

def one(locators,missing):
    for loc in locators:
        n=loc.count()
        visible=[loc.nth(i) for i in range(min(n,30)) if loc.nth(i).is_visible()]
        if len(visible)==1:return visible[0]
        if len(visible)>1:raise WebError('มีหลายช่องหรือปุ่มชื่อเดียวกัน ขอหน้าที่เจาะจงขึ้น')
    raise WebError(missing)

class Browser:
    def __init__(self,transport,guard):
        self.net=transport
        self.guard=guard
        self.sent=False
        self.accepted=False
        self.post=None
        self.problem=None
        self.search=None
        self.network_log=[]
        self.profile=None
        self.cookies={}
        self.images=0
        self.response_code=None
        self.root=''
        self.document=''
        self.last_status=0

    def handle(self,route):
        req=route.request
        try:
            self.guard()
            if req.resource_type=='image':
                if self.images>=5:return route.abort()
                self.images+=1
            elif req.resource_type not in ('document','stylesheet','script','xhr','fetch','font'):
                return route.abort()
            if req.resource_type=='document' and req.frame.parent_frame is not None:return route.abort()
            dest=canonical(req.url)
            if not same(self.root,dest):
                if req.resource_type=='document':raise WebError('ลิงก์พาออกนอกเว็บที่อนุญาต จึงยังไม่เปิด')
                return route.abort()
            method=req.method
            body=None
            headers={}
            if method=='POST':
                if not self.post or self.sent:return route.abort()
                grant=self.post
                if dest!=grant['endpoint'] or req.resource_type!='document':return route.abort()
                body=req.post_data_buffer or b''
                content_type=req.headers.get('content-type','')
                if not content_type.startswith('application/x-www-form-urlencoded') or len(body)>32000:
                    raise WebError('ใช้แบบฟอร์มข้อความปกติเท่านั้น')
                pairs=parse_qsl(body.decode(),keep_blank_values=True,max_num_fields=65)
                for name,value in grant['values'].items():
                    if [v for k,v in pairs if k==name]!=[value]:
                        raise WebError('ข้อมูลในแบบฟอร์มเปลี่ยน จึงยังไม่ส่ง')
                if any(re.search(PRIVATE,k,re.I) for k,v in pairs):raise WebError('แบบฟอร์มมีข้อมูลที่ไม่ควรส่ง')
                # Never silently submit pre-checked options, unrelated fields, or hidden actions.
                for k,v in pairs:
                    if k in grant['values'] or not v:continue
                    if k==grant.get('submit_name') and v==grant.get('submit_value'):continue
                    if re.fullmatch(r'(?:_?csrf(?:middleware)?(?:[_-]?token)?|_token|__RequestVerificationToken|authenticity_token|_wpnonce)',k,re.I):continue
                    raise WebError('เว็บมีค่าเพิ่มเติมที่ไม่ได้สั่งให้กรอก จึงยังไม่ส่ง')
                headers={'content-type':content_type,'origin':'https://'+urlsplit(self.root).netloc,'referer':self.document}
                grant['before']()
                self.sent=True
            elif method!='GET':return route.abort()
            if self.search and req.resource_type=='document':
                dest_q=parse_qsl(urlsplit(dest).query,keep_blank_values=True,max_num_fields=65)
                if self.search not in dest_q:raise WebError('ไม่พบคำค้นในลิงก์ เว็บนี้ใช้การค้นหาแบบอื่น')
                self.search=None
            if self.profile:
                # Forward only the dedicated browser's own per-request, path-scoped
                # header to the already checked identical origin. Never store it.
                session=req.all_headers().get('cookie')
                if session:headers['cookie']=session
            elif self.cookies:headers['cookie']='; '.join(k+'='+v for k,v in self.cookies.items())
            result=self.net.fetch(dest,method,body,headers)
            if method=='POST':
                self.response_code=result.status
                self.accepted=200<=result.status<400
            if req.resource_type=='document':
                self.document=dest;self.last_status=result.status
            for cookie in ([] if self.profile else result.cookies[:24]):
                key,sep,val=cookie.split(';')[0].partition('=')
                if sep and re.fullmatch('[a-zA-Z0-9_.-]{1,80}',key) and len(val)<4096 and not re.search(r'[\s\x00-\x1f;]',val):
                    self.cookies[key]=val
            if result.status in (301,302,303,307,308):
                if self.profile:
                    raise WebError('เว็บบัญชีขอย้ายหน้า เลือกหน้าที่ลงชื่อเข้าใช้แล้วจากตั้งค่า')
                # Chromium can follow redirects without re-entering Playwright's route.
                # Follow manually below, with a fresh validation for every hop.
                if method=='POST' and result.status in (307,308):raise WebError('เว็บขอส่งซ้ำ จึงหยุดไว้เพื่อตรวจผล')
                nxt=canonical(urljoin(dest,result.headers.get('location','')))
                for _ in range(4):
                    if not same(self.root,nxt):raise WebError('เว็บขอเปลี่ยนปลายทาง จึงไม่ได้ตามลิงก์')
                    result=self.net.fetch(nxt,headers={'cookie':'; '.join(k+'='+v for k,v in self.cookies.items())} if self.cookies else {})
                    if req.resource_type=='document':
                        self.document=nxt;self.last_status=result.status
                    if result.status not in (301,302,303,307,308):break
                    nxt=canonical(urljoin(nxt,result.headers.get('location','')))
                else:raise WebError('เว็บเปลี่ยนเส้นทางซ้ำ')
            self.network_log.append((method,urlsplit(dest).path,result.status))
            return route.fulfill(status=result.status,headers={k:v for k,v in result.headers.items() if k!='location'},body=result.body)
        except Exception as exc:
            if req.resource_type=='document' or isinstance(exc,work.Interrupted):
                self.problem=exc if isinstance(exc,(WebError,work.Interrupted)) else WebError('โหลดหน้าที่ระบุไม่สำเร็จ')
            try:route.abort()
            except Exception:pass

    def visit(self,url,steps,folder,grant=None,scripted=False,profile=None):
        from playwright.sync_api import sync_playwright,Error
        self.root=canonical(url)
        self.profile=profile
        self.guard()
        try:
            with sync_playwright() as pw:
                options=dict(executable_path=browser_path(),headless=True,
                    chromium_sandbox=True,args=['--disable-background-networking','--no-first-run','--disable-sync',
                      '--disable-extensions','--disable-component-update','--disable-features=MediaRouter',
                      '--host-resolver-rules=MAP * ~NOTFOUND','--proxy-server=http://127.0.0.1:9',
                      '--proxy-bypass-list=<-loopback>','--force-webrtc-ip-handling-policy=disable_non_proxied_udp'])
                policy=dict(java_script_enabled=scripted and not grant,accept_downloads=False,
                            service_workers='block',permissions=[],viewport={'width':1230,'height':810},locale='th-TH')
                if profile:
                    ctx=pw.chromium.launch_persistent_context(str(profile),**options,**policy)
                    browser=ctx
                else:
                    browser=pw.chromium.launch(**options)
                    ctx=browser.new_context(**policy)
                try:
                    ctx.route('**/*',self.handle)
                    ctx.route_web_socket('**/*',lambda ws:ws.close())
                    page=ctx.pages[0] if ctx.pages else ctx.new_page()
                    ctx.on('page',lambda other:other.close() if other!=page else None)
                    page.on('dialog',lambda dlg:dlg.dismiss())
                    page.set_default_timeout(4500)
                    page.set_default_navigation_timeout(25000)
                    page.goto(self.root,wait_until='domcontentloaded')
                    if scripted:page.wait_for_timeout(650)
                    return self.act(page,steps,grant,folder)
                finally:browser.close()
        except Error as e:
            if self.problem:raise self.problem from e
            raise WebError('เบราว์เซอร์ยังเปิดหรือโต้ตอบกับหน้านี้ไม่ได้ ลองระบุชื่อปุ่มบนหน้าที่เห็น') from e

    def check(self):
        self.guard()
        if self.problem:raise self.problem
        if not 200<=self.last_status<300:raise WebError('เว็บไซต์ตอบกลับ '+str(self.last_status)+' ยังไม่ได้ผลลัพธ์ที่ใช้ได้')

    def act(self,page,steps,grant,folder):
        self.check()
        done=['เปิดเว็บและเก็บภาพหน้าจอ'] if not steps else []
        tables=[]
        entries={}
        form=None
        before=''
        candidate=None
        for action,value in steps:
            self.check()
            if action=='tables':
                import sheets
                tables=sheets.extract(page)
                done.append('เก็บตารางในหน้าเว็บ '+str(len(tables))+' ตาราง')
            if action=='link':
                link=one([page.get_by_role('link',name=exact(value)),page.get_by_text(value,exact=True).locator('xpath=ancestor-or-self::a[1]')],'หาเมนู '+value+' ไม่พบ')
                href=link.get_attribute('href')
                if not href:raise WebError('เมนูนี้ไม่มีลิงก์ให้เปิดอย่างปลอดภัย')
                dest=canonical(urljoin(self.document,href))
                if not same(self.root,dest):raise WebError('เมนูนี้อยู่คนละโดเมน ลองระบุเว็บปลายทางโดยตรง')
                page.goto(dest,wait_until='domcontentloaded')
                done.append('เปิดเมนู '+value)
            if action=='search':
                field=one([page.get_by_role('searchbox'),page.locator('input[name="q"]'),page.locator('input[name="search"]'),
                           page.get_by_placeholder(re.compile('search|ค้นหา',re.I))],'ไม่พบช่องค้นหาสาธารณะ')
                f=field.locator('xpath=ancestor::form[1]')
                if not f.count() or (f.get_attribute('method') or 'get').lower()!='get':raise WebError('เว็บนี้ไม่ได้ใช้ลิงก์ค้นหาแบบอ่านอย่างเดียว')
                endpoint=canonical(urljoin(self.document,f.get_attribute('action') or self.document))
                if not same(self.root,endpoint):raise WebError('ช่องค้นหาส่งไปอีกเว็บไซต์หนึ่ง')
                name=field.get_attribute('name')
                if not name or re.search(PRIVATE,name+' '+value,re.I):raise WebError('ช่องค้นหานี้ยังใช้ไม่ได้')
                self.search=(name,value)
                field.fill(value)
                with page.expect_navigation(wait_until='domcontentloaded'):
                    field.press('Enter')
                done.append('ค้นหา '+value)
            if action=='field':
                key,text=value
                if re.search(PRIVATE,key+' '+text,re.I):raise WebError('ไม่กรอกข้อมูลส่วนตัวสำคัญหรือข้อมูลชำระเงิน')
                field=one([page.get_by_label(exact(key)),page.get_by_role('combobox',name=exact(key)),
                           page.get_by_role('textbox',name=exact(key)),
                           page.get_by_placeholder(exact(key))],'ไม่พบช่อง '+key)
                tag=field.evaluate('(el) => el.tagName.toLowerCase()')
                if (tag not in ('input','textarea','select') or field.is_disabled() or
                    (field.get_attribute('type') or 'text').lower() not in ('text','email','tel','url','number','search','textarea')):
                    raise WebError('กรอกได้เฉพาะข้อความหรือรายการที่เลือกได้ค่าเดียว')
                name=field.get_attribute('name')
                if not name or name in entries or re.search(PRIVATE,name,re.I):raise WebError('ช่องกรอกซ้ำหรือไม่เหมาะกับข้อมูลนี้')
                f=field.locator('xpath=ancestor::form[1]')
                if not f.count():raise WebError('ยังไม่พบฟอร์มที่ผูกกับช่องนี้')
                if form is None:
                    form=f
                    form.evaluate('(el) => el.setAttribute("data-zorju-active","yes")')
                if f.get_attribute('data-zorju-active')!='yes':raise WebError('กรอกคนละฟอร์ม ขอให้เลือกเพียงฟอร์มเดียว')
                if tag=='select':
                    options=field.evaluate('(el) => el.multiple ? [] : Array.from(el.options).filter(o=>!o.disabled).map(o=>[o.label.trim(),o.value])')
                    values=[v for label,v in options if compact(label).casefold()==compact(text).casefold()]
                    if len(values)!=1 or not values[0] or re.search(PRIVATE,values[0],re.I):raise WebError('ไม่พบตัวเลือกที่ตรงเพียงรายการเดียวในช่อง '+key)
                    field.select_option(value=values[0])
                    expected=values[0]
                    done.append('เลือก '+key)
                else:
                    field.fill(text)
                    expected=text
                    done.append('กรอก '+key)
                if field.input_value()!=expected:raise WebError('ตรวจค่าที่กรอกไม่ผ่าน')
                entries[name]=expected
            if action=='send':
                if not entries or not grant or form is None or urlsplit(self.document).query or self.document!=grant['url']:
                    raise WebError('ยังไม่มีสิทธิ์ส่งจากหน้านี้')
                if (form.get_attribute('method') or 'get').lower()!='post':raise WebError('แบบฟอร์มนี้ส่งด้วยวิธีอื่น')
                endpoint=canonical(urljoin(self.document,form.get_attribute('action') or self.document),False)
                if endpoint!=grant['endpoint']:raise WebError('ปลายทางส่งฟอร์มเปลี่ยน จึงยังไม่ได้ส่ง')
                btn=one([form.get_by_role('button',name=exact(grant['button']))],'ยังไม่พบปุ่มที่มอบสิทธิ์ไว้')
                if re.search(PRIVATE,form.inner_text(),re.I):raise WebError('พบขั้นตอนบัญชีหรือการเงิน จึงยังไม่ส่ง')
                before=compact(page.locator('body').inner_text())
                if grant['success'].casefold() in before.casefold():raise WebError('ข้อความยืนยันมีอยู่ก่อนกดส่ง จึงตรวจผลไม่ได้')
                if btn.get_attribute('formaction') or btn.get_attribute('formmethod'):
                    raise WebError('ปุ่มนี้เปลี่ยนวิธีส่งหรือปลายทางของฟอร์ม')
                if grant.get('expected') and forms.fingerprint(entries)!=grant['expected']:
                    raise WebError('ค่าช่องกรอกเปลี่ยนจากตัวอย่างที่เจ้าของดู จึงยังไม่ส่ง')
                self.post=dict(grant,values=entries,submit_name=btn.get_attribute('name'),submit_value=btn.get_attribute('value'))
                with page.expect_navigation(wait_until='domcontentloaded',timeout=14000):btn.click()
                self.post=None
                self.check()
                if not self.accepted or not self.sent:raise WebError('ยังยืนยันการส่งไม่ได้')
                done.append('ส่งแบบฟอร์มและได้รับคำตอบจากเว็บ')
        self.check()
        if form is not None and not self.sent:
            endpoint=canonical(urljoin(self.document,form.get_attribute('action') or self.document),False)
            if same(self.root,endpoint):
                candidate=dict(url=self.document,endpoint=endpoint,digest=forms.fingerprint(entries),session=bool(self.profile),buttons=[compact(t)[:70] for t in form.get_by_role('button').all_inner_texts()][:5])
            done.append('บันทึกภาพตัวอย่างไว้ ยังไม่ส่ง')
        if not page.locator('body').count():raise WebError('ไม่พบเนื้อหาที่เปิดดูได้')
        text=compact(page.locator('body').inner_text())[:28000]
        if self.sent and grant['success'].casefold() not in text.casefold():raise WebError('เว็บตอบแล้ว แต่ไม่พบข้อความยืนยันที่ตั้งไว้')
        if not text and not entries:raise WebError('ไม่พบข้อความที่อ่านได้จากหน้านี้')
        if re.search('checking your browser|verify you are human|just a moment\\.\\.\\.|ยืนยันว่าคุณเป็นมนุษย์',text[:350],re.I):
            raise WebError('เว็บไซต์ขอให้ยืนยันตัวตนก่อนอ่าน')
        image=page.screenshot(type='png',animations='disabled',timeout=9000)
        work.atomic(folder/'page.png',image)
        return dict(title=compact(page.title())[:240],url=self.document,text=text,actions=done,
                    preview=candidate,posted=self.sent,status=self.last_status,screenshot='page.png',tables=tables)
