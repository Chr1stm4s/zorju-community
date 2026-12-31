"""Cross-check a recorded dashboard against Git and independently grouped source data."""
import csv,io,json,sqlite3,subprocess,sys,tarfile
from pathlib import Path

def verify(folder):
    def git(*args):
        return subprocess.check_output(['git',*args],cwd=Path(__file__).resolve().parents[2]).decode('utf8')
    commits=git('rev-list','--reverse','0f2039b5576f84a4bfa494d7cf0d0b8badca21e2').splitlines()
    with (folder/'history.csv').open(encoding='utf-8-sig') as f:source=list(csv.DictReader(f))
    versions=list(dict.fromkeys(row['Version'] for row in source))
    assert len(versions)==len(commits)
    for version,commit in zip(versions,commits):
        assert '<Version>'+version[1:]+'</Version>' in git('show',commit+':desktop/Zorju.csproj')
        sizes={path:int(meta.split()[-1]) for meta,path in
               (line.split('\t') for line in git('ls-tree','-rl',commit).splitlines())}
        archive=subprocess.check_output(['git','archive','--format=tar',commit],cwd=Path(__file__).resolve().parents[2])
        with tarfile.open(fileobj=io.BytesIO(archive),mode='r:') as snapshot:
            counts={entry.name:sum(1 for _ in snapshot.extractfile(entry)) for entry in snapshot if entry.isfile()}
        wanted={path for path in sizes if Path(path).suffix in {'.py','.js','.mjs','.cs','.ps1','.html','.css'}
                and Path(path).name not in ('three.core.js','three.module.js','RoundedBoxGeometry.js')}
        seen=set()
        for row in source:
            if row['Version']!=version:continue
            name=row['Source']
            assert name not in seen
            assert sizes[name]==int(row['Bytes']) and counts.get(name,0)==int(row['Lines']),(version,name)
            seen.add(name)
        assert seen==wanted
    print('Matched Git',len(source),'rows',len(versions),'versions')
    db=sqlite3.connect(':memory:')
    db.execute('CREATE TABLE files(Version,Area,Language,Source,Lines INTEGER,Bytes INTEGER)')
    db.executemany('INSERT INTO files VALUES(:Version,:Area,:Language,:Source,:Lines,:Bytes)',source)
    data=json.loads((folder/'activity.json').read_text(encoding='utf8'))
    assert len({x['job'] for x in data['activity']})==1 and data['state']=='done'
    seen=set()
    for i,s in enumerate(data['plan'],1):
        if s['tool']!='pivot':continue
        group,metric,filters=s['group'],s['measure'],s['where']
        assert group in source[0] and metric in ('Lines','Bytes') and all(k in source[0] for k in filters)
        where=' WHERE '+' AND '.join(k+'=?' for k in filters) if filters else ''
        result=db.execute(f'SELECT {group},count(*),sum({metric}) FROM files{where} GROUP BY {group}',list(filters.values())).fetchall()
        with (folder/f'view-{i:02}.csv').open(encoding='utf-8-sig') as f:
            rows=list(csv.reader(f))
            assert rows[0]==[group,'Count','Sum '+metric]
            assert sorted((k,int(n),int(v)) for k,n,v in rows[1:])==sorted(result)
        seen.add((group,metric,tuple(filters.items())))
        print(i,group,metric,filters,len(result),'groups. Max',max(result,key=lambda r:r[2]))
    expected={('Version',m,()) for m in ('Lines','Bytes')}
    expected.update((g,'Lines',(('Version',v),)) for v in (versions[0],versions[-1]) for g in ('Language','Area'))
    expected.add(('Source','Lines',(('Version',versions[-1]),)))
    assert expected<=seen,expected-seen
    print('All requested views and sums verified')

if __name__=='__main__':verify(Path(sys.argv[1]))
