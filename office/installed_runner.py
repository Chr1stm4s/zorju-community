"""Reuse a signed console interpreter registered by WinGet without trusting PATH or upgrading it."""
from __future__ import annotations
from pathlib import Path
import re
import winrepo as repo,native_setup as setup,projects

SUFFIX='_Microsoft.Winget.Source_8wekyb3d8bbwe'
def registered(command,package=None):
    if not re.fullmatch(repo.COMMAND,command):return
    for entry in setup.registry():
        code=entry['product']
        if entry['scope']!='user' or not code.endswith(SUFFIX):continue
        identifier=code[:-len(SUFFIX)]
        if package and identifier!=package:continue
        if not repo.safe_id(identifier) or not re.fullmatch(repo.VER,entry['version']):continue
        if repo.normalized(command) not in repo.normalized(identifier+entry['name']):continue
        root=setup.directory('Microsoft','WinGet','Packages',code)
        if Path(entry['location'])!=root or not projects.safe(root):continue
        for folder in [root,*sorted(root.iterdir())[:128]]:
            if not projects.safe(folder) or not folder.is_dir():continue
            file=folder/(command+'.exe')
            if not projects.safe(file) or not file.is_file() or not 256<file.stat().st_size<=268435456:continue
            # Only self-contained executables. An adjacent unregistered DLL must not become a dependency.
            if file.stat().st_nlink!=1 or next(folder.glob('*.dll'),None):continue
            yield identifier,entry,file

def existing(command,guard,report):
    seen=set()
    for identifier,entry,file in registered(command):
        if identifier in seen:continue
        seen.add(identifier)
        guard()
        report('ตรวจตัวรันเดิมที่ Windows ลงทะเบียนไว้ · '+entry['name'])
        sha=repo.filehash(file)
        with setup.locked_file(file,sha):verified=setup.signature(file)
        guard()
        repo.verify_source()
        info=repo.winget(['show','--exact','--source','winget','--id',identifier],optional=True)
        if (not re.search(r'^Found '+re.escape(entry['name'])+r' \['+re.escape(identifier)+r'\]\s*$',info,re.M) or
            entry['publisher']!=repo.headers(info,'Publisher') or not repo.license_ok(repo.headers(info,'License')) or
            repo.DENY.search(info.split('Installer:')[0].split('License:')[0])):continue
        return dict(origin='registered',package=identifier,version=entry['version'],sha256=sha,**verified)

def locate(binding):
    for _,entry,file in registered(binding['command'],binding['package']):
        if entry['version']==binding['version'] and repo.filehash(file)==binding['sha256']:return file
    raise repo.WindowsError('โปรแกรมเดิมย้ายที่หรือเปลี่ยนรุ่นแล้ว ต้องตรวจตัวรันใหม่')
