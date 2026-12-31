"""Opt-in live recording. Requires Edge, Playwright with video, FFmpeg and local Ollama.
The capture page hosts the unmodified room plus a read-only monitor of the activity database.
"""
import contextlib,sys,json,queue,time,shutil,subprocess,tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base))
import engine,brain,work,crew

brief='ทุกคน แบ่งงานกันเองทั้งทีม เขียนคู่มือเปิดร้านกาแฟชุมชนสำหรับมือใหม่ตั้งแต่เริ่มวางแผนจนจบเดือนแรก รวมเป็นเล่มเดียว เน้นประสบการณ์ลูกค้าและการทำงานหน้าร้าน ใช้ภาษาไทย แต่ละบทมี 3 ขั้นตอนสั้น ๆ กับตัวอย่างหนึ่งประโยค'
names=['มิน','ใบชา','นที','ฟ้า','ข้าว','อิง','ดาว','ก้อง','ต้น','เมย์']
monitor="""<!doctype html><html lang="th"><meta charset="utf-8">
<style>
@font-face{font-family:Room;src:url(Anuphan.woff2)}
*{box-sizing:border-box}body{margin:0;background:#0c2028;color:#f9f3df;font:17px Room,'Leelawadee UI',sans-serif;display:grid;grid-template-columns:1fr 352px;height:100vh}
iframe{border:0;width:100%;height:100%}aside{border-left:1px solid #29414b;padding:24px 22px;display:flex;flex-direction:column;gap:14px}
header, .row{display:flex;justify-content:space-between;align-items:center}
header{color:#c4e882;font-weight:600}time{color:#dfefee;font-variant-numeric:tabular-nums}
h2,p{margin:0}h2{font-size:21px}p{font-size:16px;line-height:1.5;color:#d2e2dd}
#box{border-radius:14px;padding:16px;background:#19333c}#box b{color:#ffcd86;font-size:14px}
#team{flex:1;display:grid;grid-auto-rows:1fr;min-height:0}.row{gap:8px;border-bottom:1px solid #213a42}
.row b{min-width:46px}.row span{flex:1;color:#c8d7d7;font-size:14px;line-height:1.3;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;width:0}
.row i{font:600 13px Room,'Leelawadee UI';color:#f4c68b}
#note{font-size:15px;color:#bddf95;height:52px;overflow:hidden}
</style>
<iframe src="/"></iframe><aside><header>● &nbsp; บันทึกสดจากเครื่อง <time>00:00</time></header>
<div id="box"><b id="label">คำสั่งเดียว</b><p id="order"></p></div>
<h2 id="progress">ทีมงาน</h2><div id="team"></div><div id="note"></div></aside>
<script>
const $=s=>document.getElementById(s),start=Date.now();
setInterval(()=>{document.querySelector('time').textContent=new Date(Date.now()-start).toISOString().slice(14,19)},250);
function show(data){
 $('order').textContent=data.order;$('label').textContent=data.label;
 $('progress').textContent=data.progress;
 $('note').textContent=data.note;
 $('team').replaceChildren(...data.actors.map(values=>{
 const row=document.createElement('div');row.className='row';
 ['b','span','i'].forEach((tag,i)=>{let field=document.createElement(tag);field.textContent=values[i];row.append(field)});
 return row
 }))
}
</script></html>"""

def main(model):
    work.check_queue(work.OLLAMA)
    assert model in work.models()
    out=base/'build'/('live-'+time.strftime('%Y%m%d-%H%M%S'))
    out.mkdir(parents=True)
    print(out,flush=True)
    events=queue.SimpleQueue()
    def emit(event,**data):
        events.put(dict(event=event,**data))
    with tempfile.TemporaryDirectory() as root,sync_playwright() as api,contextlib.ExitStack() as cleanup:
        office=engine.Office(Path(root),emit)
        cleanup.callback(office.db.close)
        office.available=[model]
        office.configure(dict(owner='เจ้าของ',office='บ้านใบไม้',first=names[0],model=model))
        for name in names[1:]:office.hire(name)
        office.set('autoDecor',False)
        while not events.empty():events.get()
        assert office.profile()['parallel']=='auto' and len(office.people())==len(names)
        print(model,office.roster.spec,'auto',office.roster.recommended,flush=True)
        size=dict(width=1536,height=864)
        browser=api.chromium.launch(channel='msedge',headless=True,args=['--enable-unsafe-swiftshader'])
        context=browser.new_context(viewport=size,record_video_dir=str(out),record_video_size=size)
        page=context.new_page()
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        def route(r):
            name=r.request.url.split('/')[-1] or 'index.html'
            if name=='live':return r.fulfill(body=monitor,content_type='text/html; charset=utf-8')
            path=base/'ui'/name
            if path.is_file():return r.fulfill(path=str(path))
            r.abort()
        page.route('https://office.zorju.invalid/**',route)
        page.add_init_script("""if(window!==window.top)window.chrome.webview={addEventListener:(k,f)=>window.receive=f,postMessage:s=>window.submitNative(JSON.parse(s))}""")
        def native(m):
            if m['op']=='hello':office.state()
            elif m['op'] in ('decorTick','decorPlace','layoutApply','layoutSuggest','objectUse'):office.dispatch(m)
        page.expose_function('submitNative',native)
        peak=0
        def drain():
            nonlocal peak
            batch=[]
            while not events.empty():
                message=events.get()
                if message['event']=='state':
                    peak=max(peak,len(message['crew']))
                    if batch and batch[-1]['event']=='state':batch.pop()
                batch.append(message)
            if batch:frame.evaluate('events=>events.forEach(data=>window.receive({data}))',batch)
        def update(j):
            with office.lock:
                d=brain.read(office,j)
                live={x['actor']:x for x in office.roster.view()}
            assigned={s['who']:(str(n),s['task']) for n,s in enumerate(d.get('steps',[]),1) if s.get('section')}
            actors=[]
            finished=0
            for name in names:
                n,topic=assigned.get(name,('',d.get('bids',{}).get(name,{}).get('offer','')))
                ok=n in d.get('done',{})
                finished+=int(ok)
                if name in live and live[name]['phase']=='ตรวจงาน':topic=live[name]['title']
                phase=live.get(name,{}).get('phase') or ('ผ่านแล้ว' if ok else 'รอตรวจ' if n in d.get('drafts',{}) else 'พร้อม' if topic else 'รอรับงาน')
                actors.append([name,topic or '—',phase])
            progress=('ตรวจผ่าน '+str(finished)+' / '+str(len(names))+' บท' if assigned else 'ข้อเสนอ '+str(len(d.get('bids',{})))+' / '+str(len(names)))
            label='ส่งงานแล้ว' if j and j['state']=='done' else 'คำสั่งเดียว' if j else 'โจทย์ที่จะส่งให้ทีม'
            note=j['detail'] if j else 'ประเมินอัตโนมัติ · '+str(office.roster.recommended)+' คนพร้อมกัน'
            page.evaluate('d=>show(d)',dict(order=brief,actors=actors,progress=progress,label=label,note=note))
            return d
        try:
            page.goto('https://office.zorju.invalid/live')
            frame=page.frames[1]
            drain()
            frame.wait_for_selector('body.ready')
            update(None)
            page.wait_for_timeout(1800)
            start=time.time()
            office.worker.start()
            office.say(brief)
            assert len(office.jobs())==1
            previous=''
            while True:
                drain()
                job=office.jobs()[0]
                d=update(job)
                current=(job['state'],len(d.get('bids',{})),len(d.get('done',{})),job['detail'])
                if previous!=current:
                    print(round(time.time()-start,1),current,flush=True)
                    previous=current
                assert not errors,errors
                if job['state'] not in ('queue','run','deferred'):break
                if time.time()-start>5400:raise TimeoutError('local job')
                page.wait_for_timeout(300)
            rows=office.sql("SELECT job,rev,actor,step,phase,title,start,finish,outcome FROM activity ORDER BY start")
            assert job['state']=='done',job['detail']
            writers=[x for x in rows if x['phase']=='เขียนเอกสาร' and x['step']<=len(names)]
            first={}
            for row in writers:first.setdefault(row['actor'],row)
            overlap=(min(r['finish'] for r in first.values())-max(r['start'] for r in first.values()))/1e9
            print('Writing overlap',overlap,'seconds',flush=True)
            record=dict(prompt=brief,model=model,auto=office.roster.recommended,peak=peak,elapsed=time.time()-start,
                        reviews=[dict(step=int(n),author=v['who'],reviewer=v['reviewer'],proof=v['proof']) for n,v in d['done'].items()],
                        writingOverlapSeconds=max(0,overlap),
                        state=job['state'],offers=d['bids'],plan=d['steps'],activity=rows)
            (out/'activity.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf8')
            assert job['state']=='done' and len(office.jobs())==1 and job['rev']==1
            assert len(d['bids'])==len(names)
            assert {x['who'] for x in d['done'].values() if not x['deliver']}==set(names)
            assert all(x['who']!=x['reviewer'] and x['proof'] for x in d['done'].values())
            assert all(row['finish'] for row in rows) and len(first)==len(names)
            result=office.output/job['file']
            shutil.copyfile(result,out/'Handbook.md')
            print('DELIVERED',result.name,'peak',peak,'seconds',record['elapsed'],flush=True)
            page.wait_for_timeout(1800)
            office.preview(job)
            drain()
            frame.wait_for_selector('#preview[open]')
            page.wait_for_timeout(2500)
            for _ in range(6):
                frame.locator('#preview').evaluate('box=>box.scrollBy({top:box.clientHeight*.78,behavior:"smooth"})')
                page.wait_for_timeout(1600)
            assert not errors,errors
        finally:
            office.stop.set()
            office.wake.set()
            if office.worker.is_alive():office.worker.join(2)
            office.roster.finish(10)
            context.close()
            raw=page.video.path()
            browser.close()
        subprocess.run(['ffmpeg','-loglevel','error','-i',str(raw),'-c:v','libx264','-preset','veryfast','-crf','19','-pix_fmt','yuv420p','-movflags','+faststart',str(out/'Zorju-Live.mp4')],check=True)
        print('Video OK',out,flush=True)

if __name__=='__main__':main(sys.argv[1] if len(sys.argv)>1 else 'qwen3.5:9b')
