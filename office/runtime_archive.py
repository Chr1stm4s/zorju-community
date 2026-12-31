"""A private interpreter when the selected vendor only publishes a Windows CLI archive.
Neither an installer nor a package script runs here. Only the isolated host can use the result.
"""
from __future__ import annotations
import os,re,stat,zipfile,tempfile,time
from pathlib import Path,PurePosixPath
import projects,winrepo as repo,native_setup as setup

LIMIT=256*1024**2
def parent(office,item,create=False):
    if not repo.safe_id(item['id']) or not re.fullmatch('[a-f0-9]{64}',item['sha256']):
        raise repo.Ineligible('เลขรุ่นหรือรหัสชุดภาษาผิดรูปแบบ')
    folder=office.root/'Interpreters'
    if create:folder.mkdir(exist_ok=True)
    if not projects.safe(folder) or not folder.is_dir():raise repo.Ineligible('แฟ้มเก็บตัวรันไม่ปลอดภัย')
    return folder/item['sha256']

def member(meta,command):
    candidates=[]
    for entry in meta['members']:
        rel=entry['RelativeFilePath'].replace('\\','/')
        if not re.fullmatch(r'(?:[A-Za-z0-9_+ .-]{1,90}/){0,6}[A-Za-z0-9_+.-]{1,80}\.exe',rel,re.I):continue
        if any(s.strip(' .')!=s for s in rel.split('/')):continue
        name=PurePosixPath(rel).stem.lower()
        if name==command or str(entry.get('PortableCommandAlias','')).lower()==command:candidates.append(rel)
    if len(candidates)!=1:raise repo.Ineligible('ไม่พบตัวรันเดียวที่ตรงกับรายการผู้พัฒนา')
    return candidates[0]

def extract(archive,meta,command,target,guard):
    from pefile import PE,PEFormatError
    entry=member(meta,command)
    parent=PurePosixPath(entry).parent
    try:
        with zipfile.ZipFile(archive) as source:
            if len(source.infolist())>6000:raise ValueError()
            files={}
            for piece in source.infolist():
                rel=piece.filename.replace('\\','/')
                p=PurePosixPath(rel)
                if p.parent!=parent or not (rel.casefold()==entry.casefold() or re.fullmatch(r'[a-zA-Z0-9_+-][a-zA-Z0-9_+.-]{0,110}\.dll',p.name,re.I)):continue
                if p.as_posix()!=rel or p.name.casefold() in files:raise ValueError()
                files[p.name.casefold()]=piece
            # Resolve bundled native dependencies from PE import tables without loading any module.
            pending=[PurePosixPath(entry).name.lower()]
            seen=set();total=0
            while pending:
                guard()
                name=pending.pop(0)
                if name in seen:continue
                seen.add(name)
                piece=files[name]
                total+=piece.file_size
                if (piece.file_size<256 or total>LIMIT or len(seen)>160 or piece.flag_bits&1 or
                    stat.S_ISLNK(piece.external_attr>>16) or piece.compress_type not in (zipfile.ZIP_DEFLATED,zipfile.ZIP_STORED)):
                    raise ValueError()
                with source.open(piece) as stream:data=stream.read(piece.file_size+1)
                if len(data)!=piece.file_size:raise ValueError()
                main=name.endswith('.exe')
                with PE(data=data,fast_load=True) as pe:
                    if pe.FILE_HEADER.Machine!=0x8664 or pe.OPTIONAL_HEADER.Magic!=0x20b or not pe.FILE_HEADER.Characteristics&2:
                        raise ValueError()
                    if main and (pe.FILE_HEADER.Characteristics&0x2000 or pe.OPTIONAL_HEADER.Subsystem!=3):raise ValueError()
                    if not main and not pe.FILE_HEADER.Characteristics&0x2000:raise ValueError()
                    pe.parse_data_directories(directories=[1,13])
                    for key in ('DIRECTORY_ENTRY_IMPORT','DIRECTORY_ENTRY_DELAY_IMPORT'):
                        for imp in getattr(pe,key,[]):
                            dep=imp.dll.decode('ascii').lower()
                            if dep in files and dep.endswith('.dll') and dep not in seen:pending.append(dep)
                dest=target/(command+'.exe' if main else name)
                if os.path.isreserved(dest) or dest.parent!=target:raise ValueError()
                with dest.open('xb') as out:out.write(data)
    except (ValueError,PEFormatError,KeyError,IndexError,zipfile.BadZipFile,RuntimeError,EOFError,AttributeError,UnicodeError,OSError) as e:
        raise repo.Ineligible('ชุดภาษานี้ไม่มีโปรแกรมคอนโซล x64 ที่แยกไปใช้ได้') from e

def verify(o,record):
    root=parent(o,record['item'])
    if not projects.safe(root):raise repo.Ineligible('ไม่พบชุดภาษาที่ลงไว้ในออฟฟิศ')
    for rel,digest in record['files'].items():
        if repo.filehash(setup.executable(root,rel))!=digest:raise repo.Ineligible('ไฟล์ตัวรันในออฟฟิศเปลี่ยนไป')
    if not record['files'] or setup.libraries(root)!=record['modules']['.']:raise repo.Ineligible('ไฟล์ประกอบของตัวรันเปลี่ยนไป')
    return root

def prepare(o,item,command,validate,report,guard):
    if not re.fullmatch(repo.COMMAND,command):raise repo.Ineligible('ชื่อตัวรันไม่ถูกต้อง')
    report('ตรวจตัวรันจากเว็บผู้พัฒนาเพื่อใช้เฉพาะในออฟฟิศ · '+item['name'])
    proof=repo.publisher_page(item,guard)
    if proof['relation'] not in ('installer-link','publisher-hash'):
        raise repo.Ineligible('เว็บผู้พัฒนายังไม่ยืนยันไฟล์ชุดภาษารุ่นนี้')
    dest=parent(o,item,True)
    with tempfile.TemporaryDirectory(prefix='Zorju-Language-') as folder:
        archive,meta=repo.download(item,Path(folder),guard)
        validate(item,meta)
        with tempfile.TemporaryDirectory(dir=dest.parent) as staging:
            staging=Path(staging)
            with setup.locked_file(archive,item['sha256']):extract(archive,meta,command,staging,guard)
            exe=command+'.exe'
            files={exe:repo.filehash(setup.executable(staging,exe))}
            modules={'.':setup.libraries(staging)}
            guard()
            if not os.path.lexists(dest):staging.rename(dest)
    record=dict(item=item,meta=meta,proof=proof,private=True,display=item['name'],files=files,modules=modules,verified=int(time.time()))
    verify(o,record)
    return record
