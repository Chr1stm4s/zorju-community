"""Build a read-only view of real worker leases. Display only compact job and phase information."""
from __future__ import annotations
import re,time

def dataset(o,job=None,company=False):
    if company:
        turn=str(job['origin']) if job and o.get('company/'+str(job['origin'])) else o.get('latest_company','')
        groups=o.get('company/'+turn,[])
        if not groups:return None
        labels={g['job']:'ทีม '+str(g['number']) for g in groups}
        bundle=o.get('joined/'+turn,0)
        if bundle:labels[bundle]='รวมงาน'
        title='เวลาทำงานของ '+str(len(groups))+' ทีม'
    else:
        if not job:return None
        labels={job['id']:'งาน '+str(job['id'])}
        title='เวลาทำงานที่ '+str(job['id'])
    ids=','.join('?' for _ in labels)
    rows=o.sql(f"""SELECT a.* FROM activity a JOIN jobs j ON j.id=a.job AND j.rev=a.rev
        WHERE a.job IN ({ids}) AND NOT EXISTS(SELECT 1 FROM lines l WHERE l.turn=j.origin AND l.scope='forgot')
        ORDER BY a.start DESC,a.id DESC LIMIT 301""",*labels)
    if not rows:return None
    cut=len(rows)>300
    rows=list(reversed(rows[:300]))
    start=rows[0]['start']
    now=time.time_ns()
    end=max(start+1,max(row['finish'] or now for row in rows))
    events=[]
    points=[]
    for row in rows:
        left=max(0,row['start']-start)
        right=max(left+1,(row['finish'] or now)-start)
        events.append(dict(actor=row['actor'],job=row['job'],step=row['step'],phase=row['phase'],
                           group=labels[row['job']],start=left/1e9,finish=right/1e9,outcome=row['outcome']))
        if row['outcome']!='interrupted':
            points.extend([(left,1,row['job']),(right,-1,row['job'])])
    running=peak=overlap=multi=previous=0
    jobs={}
    for when,change,jid in sorted(points):
        if running>1:overlap+=when-previous
        if len(jobs)>1:multi+=when-previous
        running+=change
        jobs[jid]=jobs.get(jid,0)+change
        if not jobs[jid]:jobs.pop(jid)
        peak=max(peak,running)
        previous=when
    return dict(title=title,events=events,total=(end-start)/1e9,overlap=overlap/1e9,
                across=multi/1e9,company=company,peak=peak,start=start//1_000_000,cut=cut)

def command(o,key,j):
    if key in ('หยุดดูย้อนหลัง','กลับมาปัจจุบัน','กลับมาดูงานจริง','จบย้อนหลัง'):
        o.emit('endReplay')
        return True
    if not re.match(r'^(?:ขอ)?(?:ดูเวลาทำงาน|ดูเวลาทุกทีม|ดูเวลาของทุกทีม|ดูงานพร้อมกัน|ดูว่าทำงานพร้อมกัน|ย้อนดูงาน|ดูย้อนหลัง|เล่นย้อนหลัง|ย้อนดูทุกทีม|ดูการทำงานย้อนหลัง|ดูเวลาทีม)',key):
        return False
    company='ทุกทีม' in key or 'พร้อมกัน' in key or 'เวลาทีม' in key
    replay='ย้อน' in key
    data=dataset(o,j,company)
    if not data and company and 'ทุกทีม' not in key:data=dataset(o,j,False)
    if not data:o.reply('ยังไม่มีช่วงเวลาทำงานให้ดู',remember=False)
    elif replay:
        o.emit('replay',data=data)
    else:
        o.emit('preview',kind='time',title=data['title'],body=data)
        count=data['peak']
        o.reply('ทำงานพร้อมกันมากที่สุด '+str(count)+' คน' if count>1 else 'ในช่วงนี้ทำงานทีละคน',remember=False)
    return True
