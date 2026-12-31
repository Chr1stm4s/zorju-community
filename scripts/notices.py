"""Collect redistribution notices from the actual build environment."""
import sys,os,json
from pathlib import Path
site=Path(sys.prefix)/'Lib'/'site-packages'
packages=Path(os.getenv('NUGET_PACKAGES',Path.home()/'.nuget/packages'))
assets=json.loads(Path('desktop/obj/project.assets.json').read_text('utf8'))
roots=[(path.name,path) for path in sorted(site.glob('*.dist-info'))]
roots.extend([('Python',Path(sys.base_prefix)),('Playwright',site/'playwright/driver/package')])
for name in ['microsoft.netcore.app.runtime.win-x64','microsoft.windowsdesktop.app.runtime.win-x64','microsoft.web.webview2']:
    paths=[p for p in (packages/name).iterdir() if p.is_dir()]
    exact=[p for p in paths if (name+'/'+p.name).lower() in {k.lower() for k in assets['libraries']}]
    path=max(exact or paths,key=lambda p:tuple(map(int,p.name.split('.'))))
    roots.append((name+' '+path.name,path))
with Path('dist/Notices.txt').open('w',encoding='utf8') as out:
    for name,folder in roots:
        for path in sorted(folder.iterdir()):
            if not any(x in path.name.lower() for x in ['license','notice','copying','thirdparty']):continue
            for item in ([path] if path.is_file() else sorted(path.rglob('*'))):
                if item.is_file() and item.suffix.lower() in ('','.txt','.md','.rst','.rtf'):
                    print('\n====',name,item.relative_to(folder),'====\n',item.read_text('utf8',errors='replace'),file=out)
