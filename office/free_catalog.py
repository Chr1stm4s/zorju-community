"""Read metadata from Scoop Main. Never load Scoop, execute hooks, or accept a model-supplied URL."""
from __future__ import annotations
import hashlib,io,json,re,struct,zipfile,stat
from pathlib import PurePosixPath
from urllib.parse import urlsplit
import internet,work

MAIN='https://codeload.github.com/ScoopInstaller/Main/zip/refs/heads/master'
INDEX_LIMIT=10*1024**2
LIMIT=64*1024**2
CODE=r'[a-z0-9][a-z0-9+._-]{0,62}'
RELEASE=re.compile(r'https://github\.com/([A-Za-z0-9_-]{1,60})/([A-Za-z0-9_.-]{1,100})/releases/download/([A-Za-z0-9_.+-]{1,90})/([A-Za-z0-9_.+-]{2,175}\.(?:exe|zip))',re.I)
# License identifiers, never individual package names. Unknown or mixed non-free terms are ineligible.
FREE=re.compile(r'(?:MIT|BSD-[23]-Clause|Apache-2\.0|ISC|0BSD|Zlib|MPL-2\.0|Unlicense|CC0-1\.0|BSL-1\.0|(?:L?GPL|AGPL)-(?:2\.0|2\.1|3\.0)-(?:only|or-later))',re.I)
SCRIPTS=set(('depends persist installer uninstaller innosetup shortcuts env_set env_add_path pre_install '
             'post_install pre_uninstall post_uninstall psmodule extract_to').split())
UNSUITABLE=re.compile(r'\b(?:billing|credits?|purchase|subscription|free trial|paid|trialware|shareware|premium|license key|requires? (?:a )?(?:token|account|key)|'
    r'connect to|cloud|telemetry|tunnel|proxy|server|vpn|http client|download(?:er)?|browser|scraper|upload|'
    r'shell|emulator|terminal emulator|installer|package manager|service manager|registry|bootloader|remote|'
    r'hack\w*|pentest\w*|malware|dump(?:er)?|debugger|exploit\w*|forensic\w*|security scanner|vulnerab\w*|'
    r'credential\w*|password\w*|authentica\w*|secrets?|keychain|encryption|bitcoin|cryptocurrency|'
    r'LLM|GPT|AI|artificial intelligence|machine learning|neural|upscal\w+|cuda|vulkan|gpu|'
    r'account|tokens?|passwords?|sso|ssh|vpn|oauth|tls|firewall|network\w*|daemon|database client|'
    r'system (?:settings|service|monitor|control|configuration)|delet\w*|eras\w*|recycle bin|disk|partitions?|driver|'
    r'clipboard|keyboard|mouse|tracking|screencast|desktop|tweak\w*|background|privileg\w*|'
    r'API|CI/CD|deploy\w*|kubernetes|docker|terraform|containers?|AWS|Azure|webdav|web service|'
    r'launcher|automation|executor|package management|install\w*|uninstall\w*|update\w*|nuke|'
    r'process(?:es)?|runner|arbitrary commands|webhook|web hosting|publish\w*|release manager)\b',re.I)
class Unavailable(work.Blocked):pass
class Incompatible(Unavailable):pass
class NoMatch(Unavailable):pass
def sha(payload):return hashlib.sha256(payload).hexdigest()
def no_duplicates(fields):
    value={}
    for k,v in fields:
        if k in value:raise ValueError('duplicate')
        value[k]=v
    return value

def subpath(s):
    if not isinstance(s,str) or len(s)>255:return False
    return all(re.fullmatch('[a-zA-Z0-9_+.-]{1,120}',p) and p not in ('.','..') and not p.endswith('.') for p in s.split('/'))

def entry(name,blob,commit):
    """Reduce a passive manifest to the minimum trusted information needed for one binary."""
    doc=json.loads(blob.decode('utf-8-sig'),object_pairs_hook=no_duplicates)
    if not isinstance(doc,dict) or not re.fullmatch(CODE,name):return
    arch=doc.get('architecture',{}).get('64bit',{})
    if not isinstance(arch,dict) or (doc.get('architecture') and not arch):return
    if SCRIPTS.intersection(doc) or SCRIPTS.intersection(arch):return
    version=doc.get('version','')
    desc=doc.get('description','')
    lic=doc.get('license','')
    if not isinstance(lic,str) or not all(FREE.fullmatch(x.strip()) for x in lic.split('|')):return
    if not re.fullmatch(r'[A-Za-z0-9_+.-]{1,60}',version) or version in ('nightly','latest','current'):return
    if not isinstance(desc,str) or not 3<=len(desc)<=600 or UNSUITABLE.search(desc+' '+name):return
    if any(ord(ch)<32 for ch in desc):return
    link=arch.get('url',doc.get('url',''))
    digest=arch.get('hash',doc.get('hash',''))
    if not isinstance(link,str) or not isinstance(digest,str) or not re.fullmatch(r'[a-fA-F0-9]{64}',digest):return
    link,sep,rename=link.partition('#/')
    match=RELEASE.fullmatch(link)
    if not match or any(p.startswith('.') for p in match.groups()):return
    if sep and not re.fullmatch(r'[a-zA-Z0-9_+.-]{1,110}\.(exe|zip)',rename,re.I):return
    homepage=urlsplit(doc.get('homepage',''))
    if homepage.scheme!='https':return
    if homepage.hostname=='github.com' and '/'.join(homepage.path.strip('/').split('/')[:2]).lower()!='/'.join(match.groups()[:2]).lower():return
    exe=arch.get('bin',doc.get('bin'))
    if isinstance(exe,list) and len(exe)==1:exe=exe[0]
    if isinstance(exe,list) and len(exe)==2 and isinstance(exe[1],str) and '.' not in exe[1]:exe=exe[0]
    if not isinstance(exe,str):return
    exe=exe.replace('\\','/')
    base=arch.get('extract_dir',doc.get('extract_dir',''))
    if base:exe=base.replace('\\','/').strip('/')+'/'+exe
    if not subpath(exe) or not exe.lower().endswith('.exe'):return
    if re.search(r'(?:setup|install(?:er)?)(?:[-_.]|$)',match[4],re.I):return
    if link.lower().endswith('.exe') and (rename or match[4]).lower()!=exe.lower():return
    return dict(name=name,description=desc,license=lic,version=version,source=link,checksum=digest.lower(),
                binary=exe,alias=PurePosixPath(exe).stem.lower(),commit=commit,manifest=sha(blob))

def unpack_index(data):
    try:
        if len(data)>INDEX_LIMIT:raise ValueError()
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            commit=z.comment.decode('ascii')
            if not re.fullmatch(r'[0-9a-f]{40}',commit) or len(z.infolist())>14000:raise ValueError()
            result={}
            total=0
            for item in z.infolist():
                m=re.fullmatch(r'Main-master/bucket/('+CODE+r')\.json',item.filename)
                if not m or not 0<item.file_size<=160000:continue
                total+=item.file_size
                if total>50*1024**2 or m[1] in result:raise ValueError()
                try:tool=entry(m[1],z.read(item),commit)
                except (ValueError,TypeError,AttributeError,RecursionError):continue
                if tool:result[m[1]]=tool
            if not result:raise ValueError()
            return result
    except (ValueError,RuntimeError,zipfile.BadZipFile,OSError,EOFError) as e:
        raise Unavailable('ตรวจคลังโปรแกรมฟรีไม่ผ่าน ยังไม่ได้ติดตั้ง') from e

class Releases(internet.PublicHTTPS):
    accept_files=True
    def download(self,url):
        index=url==MAIN
        if not index and not RELEASE.fullmatch(url):raise Unavailable('ที่มาของแพ็กเกจไม่ตรงกับแหล่งที่ตรวจได้')
        self.left=self.per_response=INDEX_LIMIT if index else LIMIT
        try:
            r=self.fetch(url,headers={'Accept':'application/octet-stream'})
            if not index and r.status in (301,302,303,307,308):
                target=internet.canonical(r.headers.get('location',''))
                if urlsplit(target).hostname not in ('release-assets.githubusercontent.com','objects.githubusercontent.com'):
                    raise Unavailable('แหล่งดาวน์โหลดเปลี่ยนไป ยังไม่ได้ติดตั้ง')
                r=self.fetch(target,headers={'Accept':'application/octet-stream'})
            if r.status!=200 or len(r.body)>self.per_response:raise Unavailable('ยังดาวน์โหลดไฟล์รุ่นนี้ไม่สำเร็จ')
            return r.body
        except internet.WebError as exc:raise Unavailable('เปิดแหล่งซอฟต์แวร์ที่ตรวจสอบได้ไม่สำเร็จ') from exc

def executable(tool,raw):
    if len(raw)>LIMIT or sha(raw)!=tool['checksum']:raise Unavailable('ไฟล์ไม่ตรงกับ SHA-256 ของรุ่นที่เลือก')
    try:
        if tool['source'].lower().endswith('.zip'):
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                if len(archive.infolist())>4000:raise ValueError()
                # Never extract a tree or trust a path in the archive.
                entries=[f for f in archive.infolist() if f.filename.casefold()==tool['binary'].casefold()]
                if len(entries)!=1:raise ValueError()
                item=entries[0]
                if not (256<=item.file_size<=LIMIT and not item.flag_bits&1) or stat.S_ISLNK(item.external_attr>>16):
                    raise ValueError()
                if item.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED):raise ValueError()
                with archive.open(item) as stream:payload=stream.read(LIMIT+1)
                if len(payload)!=item.file_size:raise ValueError()
        else:payload=raw
        ptr=struct.unpack_from('<I',payload,60)[0]
        if payload[:2]!=b'MZ' or not 64<=ptr<=len(payload)-100 or payload[ptr:ptr+4]!=b'PE\0\0':raise ValueError()
        machine=struct.unpack_from('<H',payload,ptr+4)[0]
        flags=struct.unpack_from('<H',payload,ptr+22)[0]
        magic=struct.unpack_from('<H',payload,ptr+24)[0]
        subsystem=struct.unpack_from('<H',payload,ptr+24+68)[0]
        if machine!=0x8664 or magic!=0x20b or not flags&2 or flags&0x2000 or subsystem!=3:raise ValueError()
        return payload
    except (ValueError,KeyError,struct.error,zipfile.BadZipFile,OSError,RuntimeError,EOFError) as exc:
        raise Incompatible('แพ็กเกจนี้ไม่มีโปรแกรมแบบพกพาสำหรับ Windows x64 ที่เปิดแยกได้') from exc
