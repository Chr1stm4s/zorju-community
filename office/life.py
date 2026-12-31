"""Visual preferences and opt-in, read-only data feeds for the office."""
import json,math,os,re,threading,time
from urllib.parse import urlencode
from urllib.request import Request
import atelier,work

REPO='Chr1stm4s/zorju-community'
MOODS=('manual','auto','creative','quiet','active','polished')
def mood(office,who,value):
    if value not in MOODS:raise ValueError()
    modes=office.get('dressModes',{})
    modes[str(who)]=value
    office.set('dressModes',modes)

def valid_layout(data,employees,objects=()):
    if not isinstance(data,dict):return False
    allowed={'desk'+str(x['id']) for x in employees}|{'sofa','left','right','cat','globe','cup'}|set(objects)
    for name,point in data.items():
        if name not in allowed or not isinstance(point,list) or len(point)!=3:return False
        if not all(type(x) in (float,int) and math.isfinite(x) and abs(x)<=500 for x in point):return False
        if type(point[2])!=int or point[2] not in range(4):return False
    return True

def valid_sky(s):
    return (isinstance(s,dict) and s.keys()=={'light','rain','station'} and
        s['light'] in ('auto','dawn','day','sunset','night') and s['rain'] in ('off','on','live') and
        isinstance(s['station'],str) and bool(re.fullmatch('[A-Z]{4}',s['station'])))

def unpack(code):
    if not isinstance(code,str) or not re.fullmatch(r'ZJ1-[RPC]-[0-9]{3,6}',code):return None
    tag=code[4]
    kind='room' if tag=='R' else 'person'
    fields=atelier.FIELDS[kind]
    keys=list(fields) if tag!='C' else ['accessory','outfit','look']
    if len(keys)!=len(code[6:]):return None
    values=dict(zip(keys,map(int,code[6:])))
    if any(values[k]>=len(fields[k].split()) for k in keys):return None
    return values

def share_url(code,title):
    if not unpack(code) or not isinstance(title,str) or not re.fullmatch(r'[\w\u0E00-\u0E7F .-]{1,44}',title.strip()):raise ValueError()
    query=urlencode({'title':'[Workshop] '+title.strip(),'body':code})
    return 'https://github.com/'+REPO+'/issues/new?'+query

def gallery(rows):
    cards=[]
    for row in rows:
        if not isinstance(row,dict) or 'pull_request' in row:continue
        code=str(row.get('body','')).strip()
        title=str(row.get('title',''))
        if not title.startswith('[Workshop] ') or not unpack(code):continue
        owner=str((row.get('user') or {}).get('login',''))
        cards.append(dict(code=code,title=title[11:][:44],author=owner[:40]))
    return cards

def community():
    # Public recipes are data, never executable plugins or remote images.
    cards=[]
    success=False
    try:
        rows=fetch('https://api.github.com/repos/'+REPO+'/issues?state=open&per_page=100')
        cards.extend(gallery(rows))
        success=True
    except (OSError,ValueError,TypeError,AttributeError):pass
    try:
        rows=fetch('https://raw.githubusercontent.com/'+REPO+'/main/workshop/gallery.json')
        for entry in rows:
            if not isinstance(entry,dict) or not unpack(entry.get('code')):continue
            cards.append(dict(title=str(entry.get('title',''))[:44],code=entry['code'],author='Zorju'))
        success=True
    except (OSError,ValueError,TypeError,AttributeError):pass
    if not success:raise ValueError()
    return dict(cards=cards)

def observation(data,station):
    row=next(x for x in data if x.get('icaoId')==station)
    stamp=int(row['obsTime'])
    if not -300<=time.time()-stamp<=7200:raise ValueError('stale')
    wet=bool(re.search(r'RA|DZ',row.get('wxString') or ''))
    return dict(station=station,raining=wet,observed=stamp)

def fetch(url):
    with work.http.open(Request(url,headers={'User-Agent':'Zorju-Community/8.15 (+https://github.com/'+REPO+')',
            'Accept':'application/json'}),timeout=12) as response:
        raw=response.read(2_000_001)
        if len(raw)>2_000_000:raise ValueError()
        return json.loads(raw)

class Life:
    def __init__(self,office):
        self.office=office
        self.cache={}
        self.busy=set()

    def dispatch(self,m):
        office=self.office
        op=m['op']
        if op in ('layoutSave','skySave'):
            with office.lock:
                layout=op=='layoutSave'
                data=m.get('data')
                ok=valid_layout(data,office.people(),office.get("objects",{})) if layout else valid_sky(data)
                if ok:
                    office.set('floorPlan' if layout else 'atmosphere',data)
                    office.state()
                office.emit('lifeSaved',op=op,ok=ok)
            return
        if op=='shareDesign':
            try:os.startfile(share_url(m.get('code'),m.get('title')))
            except Exception:office.emit('gallery',error='ตรวจชื่อแบบ หรือคัดลอกรหัสเพื่อแชร์เอง')
            return
        if op=='weather':
            s=office.get('atmosphere',{})
            if not valid_sky(s) or s['rain']!='live':return
            key=s['station']
            url='https://aviationweather.gov/api/data/metar?ids='+key+'&format=json'
            convert=lambda data:observation(data,key)
            ttl=1200
        elif op=='gallery':
            key='gallery'
            ttl=60
        else:return
        if key in self.busy:return
        when,cached=self.cache.get(key,(0,{}))
        if time.monotonic()-when<ttl and cached:
            office.emit(op,**cached)
            return
        self.busy.add(key)
        def retrieve():
            try:result=community() if key=='gallery' else convert(fetch(url))
            except Exception:
                result=dict(error='เชื่อมต่อ GitHub ไม่ได้ ลองอีกครั้งภายหลัง') if key=='gallery' else dict(station=key,error='ยังไม่มีรายงานล่าสุด')
            self.cache[key]=(time.monotonic(),result)
            self.busy.discard(key)
            if not office.stop.is_set():office.emit(op,**result)
        threading.Thread(target=retrieve,daemon=True).start()
