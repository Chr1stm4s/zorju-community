"""Create the live exercise input from the public Zorju Git history, without working tree data."""
import csv,re,subprocess
from pathlib import Path

def export(path):
    root=Path(__file__).resolve().parents[2]
    def git(*args,**kwargs):
        return subprocess.check_output(['git',*args],cwd=root,**kwargs)
    revisions=git('rev-list','--reverse','0f2039b5576f84a4bfa494d7cf0d0b8badca21e2').decode().splitlines()
    languages={'.py':'Python','.js':'JavaScript','.mjs':'JavaScript','.cs':'C#','.css':'CSS','.html':'HTML','.ps1':'PowerShell'}
    rows=[]
    for revision in revisions:
        version=re.search(r'<Version>([^<]+)</Version>',git('show',revision+':desktop/Zorju.csproj').decode('utf8')).group(1)
        for line in git('ls-tree','-r',revision).decode('utf8').splitlines():
            meta,name=line.split('\t',1)
            language=languages.get(Path(name).suffix)
            if not language or Path(name).name in ('three.core.js','three.module.js','RoundedBoxGeometry.js'):continue
            area=('Tests' if name.startswith('office/tests/') else 'Office UI' if name.startswith('office/ui/')
                  else 'Engine' if name.startswith('office/') else 'Desktop' if name.startswith('desktop/') else 'Setup & tools')
            rows.append(('v'+version,area,language,name,meta.split()[-1]))
    objects=list(dict.fromkeys(r[-1] for r in rows))
    from io import BytesIO
    stream=BytesIO(git('cat-file','--batch',input=('\n'.join(objects)+'\n').encode()))
    sizes={}
    for key in objects:
        oid,kind,n=stream.readline().split()
        assert oid.decode()==key and kind==b'blob'
        data=stream.read(int(n))
        assert stream.read(1)==b'\n'
        sizes[key]=(len(data.splitlines()),len(data))
    with path.open('w',encoding='utf-8-sig',newline='') as file:
        writer=csv.writer(file)
        writer.writerow(['Version','Area','Language','Source','Lines','Bytes'])
        for version,area,lang,name,key in rows:writer.writerow([version,area,lang,name,*sizes[key]])
    print(len(rows),'source snapshots',list(dict.fromkeys(r[0] for r in rows)),flush=True)
