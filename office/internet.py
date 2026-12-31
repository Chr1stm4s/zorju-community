"""Read public HTTPS resources, pin the address for each connection, never inherit proxy credentials."""
from __future__ import annotations
import http.client
import ipaddress
import re
import socket
import ssl
import time
from dataclasses import dataclass,field
from urllib.parse import urlsplit,urlunsplit,urljoin,quote,unquote
import work

DENY=r'(?:buy|basket|order|checkout|pay|register|sign-?up|delete|remove|unsubscribe|logout|signout|checkout|purchase|charge|transfer|withdraw|billing|oauth|sign-in|login|password|subscribe|payment|cancel|disable|destroy|terminate|confirm-order|reset|secret|access[_-]?token|sessionid|api[_-]?key)'
class WebError(work.Blocked):pass

def canonical(url,allow_query=True):
    if not isinstance(url,str) or len(url)>2048 or re.search(r'[\x00-\x20\x7f\\]',url):raise WebError('รูปแบบที่อยู่เว็บไม่ถูกต้อง')
    try:
        u=urlsplit(url)
        if u.scheme!='https' or u.port not in (None,443) or u.username is not None or u.password is not None:
            raise WebError('เปิดเฉพาะเว็บ HTTPS สาธารณะ ไม่มีรหัสผ่านในลิงก์')
        host=(u.hostname or '').encode('idna').decode('ascii').lower()
        if len(host)>253 or not re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?',host):
            raise WebError('ใช้ชื่อเว็บสาธารณะเท่านั้น')
        if host.endswith(('.local','.internal','.localhost','.lan','.home','.localdomain','.onion','.arpa')):
            raise WebError('ไม่เปิดเว็บในเครือข่ายส่วนตัว')
        if re.search(r'%(?:00|0d|0a|2f|5c|25)',u.path,re.I) or any(part in ('.','..') for part in unquote(u.path).split('/')):
            raise WebError('ที่อยู่หน้าเว็บมีทางเดินซ้อน')
        if (u.query and not allow_query) or re.search(r'(?<![A-Za-z])'+DENY+r'(?![A-Za-z])',unquote(u.path+'?'+u.query),re.I):
            raise WebError('หน้านี้มีขั้นตอนบัญชี การเงิน หรือการเปลี่ยนข้อมูลที่เปิดอัตโนมัติไม่ได้')
        return urlunsplit(('https',host,quote(u.path or '/',safe='/!*()~$+-._,:;=@%&'),
                           quote(u.query,safe='&=+-_.,;:?@/!()*%~'), ''))
    except (UnicodeError,ValueError) as exc:raise WebError('อ่านที่อยู่เว็บไม่ได้') from exc

def same(origin,url):
    return urlsplit(origin).netloc==urlsplit(url).netloc

def public(host):
    records=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
    ips=[]
    for family,kind,proto,name,where in records:
        a=ipaddress.ip_address(where[0])
        if (not a.is_global or a.is_multicast or a.is_unspecified or a.is_reserved or
            (a.version==6 and (a.ipv4_mapped or a.sixtofour or a.teredo or a in ipaddress.ip_network('64:ff9b::/96')))):
            raise WebError('เว็บนี้ชี้ไปเครือข่ายส่วนตัว จึงไม่ได้เปิด')
        if str(a) not in ips:ips.append(str(a))
    if not ips:raise WebError('หาเว็บนี้ไม่พบ')
    return sorted(ips,key=lambda v:':' in v)

@dataclass
class Answer:
    status:int
    headers:dict
    body:bytes
    cookies:list=field(default_factory=list)
    @property
    def mime(self):return self.headers.get('content-type','').split(';',1)[0].lower()
    def text(self):
        name=re.search(r'charset=["\x27 ]*([a-zA-Z0-9._-]+)',self.headers.get('content-type',''))
        codec=name[1] if name else 'utf-8'
        if codec.lower() not in ('utf-8','utf8','tis-620','windows-874','cp874','windows-1252','iso-8859-1'):codec='utf8'
        return self.body.decode(codec,errors='replace')

class PublicHTTPS:
    accept_files=False
    per_response=4*1024*1024
    def __init__(self,guard):
        self.guard=guard
        self.started=time.monotonic()
        self.left=12*1024*1024
        self.requests=0
        self.context=ssl.create_default_context()

    def fetch(self,url,method='GET',body=None,headers=None):
        self.guard()
        url=canonical(url)
        host=urlsplit(url).hostname
        if method not in ('GET','POST') or (body and (len(body)>32000 or method!='POST')):
            raise WebError('คำขออยู่นอกสิทธิ์ของทีม')
        self.requests+=1
        if self.requests>65 or self.left<=0 or time.monotonic()-self.started>75:
            raise WebError('เว็บนี้ใช้ทรัพยากรมากเกินไป ลองเลือกหน้าข้อมูลที่เจาะจงขึ้น')
        data={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36 Zorju/8.2',
              'Accept':'text/html,application/json,text/plain,*/*;q=0.5','Accept-Encoding':'identity','Accept-Language':'th,en;q=0.8'}
        for key,v in (headers or {}).items():
            if key.lower() in ('cookie','content-type','accept','origin','referer','x-csrf-token','x-xsrf-token') and len(v)<9000:
                data[key.title()]=v
        conn=http.client.HTTPSConnection(host,443,timeout=10,context=self.context)
        try:
            for address in public(host)[:3]:
                self.guard()
                try:
                    stream=socket.create_connection((address,443),timeout=8)
                except OSError:continue
                with stream:
                    if ipaddress.ip_address(stream.getpeername()[0])!=ipaddress.ip_address(address):raise WebError('ที่อยู่ปลายทางเปลี่ยน')
                    conn.sock=self.context.wrap_socket(stream,server_hostname=host)
                break
            if conn.sock is None:raise WebError('เชื่อมต่อเว็บนี้ไม่สำเร็จ')
            u=urlsplit(url)
            self.guard()
            conn.request(method,u.path+('?'+u.query if u.query else ''),body,headers=data)
            response=conn.getresponse()
            picked={k.lower():v for k,v in response.getheaders() if k.lower() in
                    ('content-type','location','content-language','content-security-policy','x-content-type-options','content-disposition')}
            if response.getheader('content-encoding','identity').lower() not in ('identity',''):
                raise WebError('เว็บส่งข้อมูลในรูปแบบที่ยังเปิดไม่ได้')
            if not self.accept_files and 'attachment' in picked.get('content-disposition','').lower():raise WebError('เว็บต้องดาวน์โหลดไฟล์ ไม่เปิดไฟล์อัตโนมัติ')
            chunks=[]
            budget=min(self.per_response,self.left)
            while True:
                self.guard()
                if time.monotonic()-self.started>75:raise WebError('เว็บตอบกลับช้าเกินไป')
                part=response.read1(min(65536,budget+1))
                if not part:break
                chunks.append(part)
                self.left-=len(part)
                budget-=len(part)
                if budget<0:raise WebError('หน้าเว็บใหญ่เกินขนาดที่อ่านได้')
            return Answer(response.status,picked,b''.join(chunks),response.headers.get_all('Set-Cookie',[]))
        except (OSError,ValueError,http.client.HTTPException) as exc:
            raise WebError('เปิดเว็บไม่ได้ ตรวจการเชื่อมต่อและใบรับรอง HTTPS') from exc
        finally:conn.close()

    def open(self,url):
        url=canonical(url)
        for i in range(6):
            reply=self.fetch(url)
            if reply.status not in (301,302,303,307,308):return url,reply
            dest=canonical(urljoin(url,reply.headers.get('location','')))
            if not same(url,dest) and urlsplit(dest).hostname.removeprefix('www.')!=urlsplit(url).hostname.removeprefix('www.'):
                raise WebError('เว็บขอเปลี่ยนไปอีกโดเมน โปรดระบุเว็บปลายทางที่ต้องการ')
            url=dest
        raise WebError('เว็บพาไปหน้าอื่นวนซ้ำ')
