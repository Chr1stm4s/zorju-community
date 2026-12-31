"""Read selected local project roots. No command, shell or link following."""
import os,re,stat,unicodedata
from pathlib import Path

def safe(p):
    try:
        s=p.lstat()
        return not p.is_symlink() and not (getattr(s,'st_file_attributes',0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    except OSError:return False

def sources(roots,extra=()):
    found=0
    for raw in roots.splitlines():
        raw=raw.strip().strip('"')
        if not raw or raw.startswith(('\\','//')):continue
        base=Path(raw)
        if not base.is_absolute() or not base.name or '..' in base.parts:continue
        if not all(safe(x) for x in (base,*base.parents)) or not base.is_dir():continue
        budget=350
        for folder,dirs,files in os.walk(base):
            parent=Path(folder)
            budget-=1
            if budget<0:break
            dirs[:]=[x for x in dirs if not x.startswith('.') and x.casefold() not in
                ('node_modules','build','dist','target','venv','appdata','logs','__pycache__')
                and safe(parent/x)]
            for name in files:
                p=parent/name
                if name.startswith('.') or re.search('token|password|credential|secret|cookie|api.key|private|รหัสผ่าน',name,re.I):continue
                if p.suffix.lower() not in {'.md','.txt','.csv','.tsv',*extra} or not safe(p):continue
                if found>=600:return
                found+=1;yield base,p

def tokens(text):
    value=unicodedata.normalize('NFC',text.lower())
    words=re.findall(r'[a-z0-9_-]{3,}',value)
    for w in re.findall('[ก-๙]+',value):
        words.extend(w[i:i+4] for i in range(len(w)-3))
    return set(words)

def select(roots,query):
    wanted=tokens(query)
    choices=[]
    for base,p in sources(roots):
        try:
            if p.stat().st_size>1024*1024:continue
            with p.open('r',encoding='utf-8-sig') as f: data=f.read(35000)
        except (OSError,UnicodeError):continue
        if re.search(r'password\s*[:=]|-----BEGIN |(?:key|secret|token)\s*[:=]|รหัสผ่าน',data,re.I):continue
        label=base.name+'/'+p.relative_to(base).as_posix()
        match=4*len(tokens(label)&wanted)
        for i in range(0,len(data),1100):
            part=data[i:i+1200]
            score=match+len(tokens(part)&wanted)
            if score>0:choices.append((score,label,data.count('\n',0,i)+1,part))
    out=[];used=set()
    for _,label,no,part in sorted(choices,reverse=True):
        if label not in used:
            out.append((label+' · บรรทัด '+str(no),part))
            used.add(label)
        if len(out)==4:break
    return out
