"""Preserve the inputs and receipts actually checked at each hand-off."""
import hashlib
import json
from pathlib import Path
import projects
import work

def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()

def companion(path,name):
    other=path.with_name(name)
    if (name!=other.name or not projects.safe(other) or not other.is_file()
        or other.resolve().parent!=path.resolve().parent):
        raise work.Blocked('ใบตรวจงานไม่ครบหรืออยู่ผิดที่')
    return other

def read(path,name):
    other=companion(path,name)
    if other.stat().st_size>2_000_000:raise work.Blocked('ใบตรวจงานมีขนาดผิดปกติ')
    return json.loads(other.read_text(encoding='utf8'))

def collect(path,tool):
    if tool=='browse':
        names=['proof.json']
        if read(path,'proof.json').get('screenshot'):names.append('page.png')
    elif tool=='run_tool':names=['receipt.json','original.txt']
    elif tool=='program':
        names=['installed.json']
        if path.with_name('sample.txt').is_file():names+=['sample.txt','original.txt']
    elif tool=='recheck':
        names=['comparison.json']
        names.extend(row['new'] for row in read(path,'comparison.json') if 'new' in row)
    elif tool=='utility':names=['tool-use.json','original.txt','checks.json']
    elif tool=='convert':names=['tool-use.json','original.txt']
    elif tool in ('desktop','install','qr','word','json','find_text','sheet'):names=['tool-use.json']
    else:names=[]
    return {name:digest(companion(path,name)) for name in names}

def capture(path,tool):
    try:
        return dict(hash=digest(path),receipts=collect(path,tool),tool=tool)
    except (OSError,ValueError,TypeError,AttributeError,KeyError,RecursionError) as exc:
        raise work.Blocked('ไฟล์หรือใบตรวจงานไม่ครบ กรุณาทวนขั้นนี้อีกครั้ง') from exc

def verify(office,folder,x):
    """Old checkpoints can predate receipt hashes. Validate the embedded digest too."""
    try:
        path=office.output/x['file']
        if (not projects.safe(path) or not path.is_file() or not path.resolve().is_relative_to(folder.resolve())
             or not folder.resolve().is_relative_to(office.output.resolve()) or digest(path)!=x['hash']):
            return None
        tool=x.get('tool')
        received=collect(path,tool)
        if 'receipts' in x and x['receipts']!=received:return None
        if tool in ('program','run_tool'):
            info=read(path,'installed.json' if tool=='program' else 'receipt.json')
            row=office.shelf.active(info['name'])
            if row['version']!=info['version']:return None
            if tool=='program':
                if row['source_hash']!=info['hash']:return None
            elif (info['digest']!=x['hash'] or info.get('source',row['source_hash'])!=row['source_hash']
                  or info.get('input',received['original.txt'])!=received['original.txt']):return None
            office.shelf.read(row)
        if tool=='browse' and read(path,'proof.json')['hash']!=x['hash']:return None
        if 'tool-use.json' in received:
            info=read(path,'tool-use.json')
            if info['hash']!=x['hash']:return None
            if info.get('mode')=='portable':
                office.cabinet.read(info['app'],info['binary'])
                if tool=='utility' and info['tests']!=received['checks.json']:return None
                if tool in ('convert','utility') and info['input']!=received['original.txt']:return None
        return path.resolve()
    except (work.Blocked,OSError,ValueError,TypeError,AttributeError,KeyError,RecursionError,RuntimeError):
        return None

def inherit(office,src_dir,dst_dir,x):
    src=verify(office,src_dir,x)
    if not src:return None
    dst_dir.mkdir(exist_ok=True)
    if not projects.safe(dst_dir) or dst_dir.resolve().parent!=dst_dir.parent.resolve():return None
    for name in [src.name,*collect(src,x.get('tool'))]:
        work.atomic(dst_dir/name,companion(src,name).read_bytes())
    new=dict(x,file=str((dst_dir/src.name).relative_to(office.output)))
    return new if verify(office,dst_dir,new) else None
