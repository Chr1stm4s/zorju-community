"""Exercise real Three.js office poses with deterministic frame times in Edge."""
from pathlib import Path
from playwright.sync_api import sync_playwright

ui=Path(__file__).resolve().parents[1]/'ui'
with sync_playwright() as api:
    browser=api.chromium.launch(channel='msedge',headless=True,args=['--enable-unsafe-swiftshader'])
    page=browser.new_page(viewport={'width':1280,'height':800})
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    def route(r):
        path=ui/(r.request.url.split('/')[-1] or 'index.html')
        if not path.is_file():return r.abort()
        if path.name!='room.js':return r.fulfill(path=str(path))
        # Drive the same update loop, omitting GPU redraws between assertions.
        js=path.read_text('utf8').replace('requestAnimationFrame(tick)','').replace('render.render(scene,camera);','')
        r.fulfill(body=js+'\nexport {passage,tick,people,seats,traffic,scene,camera,render}',content_type='text/javascript')
    page.route('https://office.zorju.invalid/**',route)
    page.goto('https://office.zorju.invalid/')
    import subprocess,json,sys
    video="--video" in sys.argv
    state=json.loads((ui.parent/"build"/"ten"/"team.json").read_text("utf8"))
    page.evaluate("""async state=>{
     const {passage,sync,tick,people,seats,traffic,render,scene,camera}=await import('./room.js');
     document.body.classList.add('ready');
     document.querySelectorAll('dialog').forEach(d=>d.close());
     document.getElementById('brandName').textContent='บ้านใบไม้';
     document.getElementById('listening').textContent='ทดสอบในเครื่อง';
     const {conflict}=await import('./room-space.js');
     if(state.crew.length!==10)throw Error('requires check_ten.py snapshot');
     sync(state);
     const busy=document.getElementById('busy');
     busy.hidden=false;busy.textContent='10 คน · เขียนคู่มือทีมออฟฟิศ';
     let time=0,waits=0;
     window.step=draw=>{
      for(let i=0;i<2;i++){
       tick(time+=50);
       if(traffic.reserved.size!==10)throw Error('missing person');
       for(const [j,a] of people.entries()){
        if(a.label.dataset.avoid==='wait')waits++;
        const path=traffic.reserved.get(a);
        if(!a.work||!path||path.spans.length<30)throw Error('incomplete avatar');
        for(const {volume} of traffic.objects)if(conflict(path,volume))throw Error('unsafe furniture path');
        for(const b of people.slice(0,j))if(conflict(path,traffic.reserved.get(b)))throw Error('unsafe crossing')
       }
      }
      const seated=people.filter((a,i)=>a.pose>.95&&Math.hypot(a.node.position.x-seats[i].x,a.node.position.z-seats[i].z)<.1).length;
      document.getElementById('line').textContent='จำลองจากงานเขียนจริง  ·  ถึงโต๊ะแล้ว '+seated+'/10 คน  ·  ตกลงให้ทาง '+passage.exchanges+' ครั้ง';
      if(draw)render.render(scene,camera);
      return [seated,passage.exchanges,waits]
     }
    }""",state)
    if video:
        out='dist/Zorju-Team.mp4'
        proc=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','image2pipe','-vcodec','mjpeg','-framerate','10','-i','-','-vcodec','libx264','-pix_fmt','yuv420p','-crf','17','-movflags','+faststart',out],stdin=subprocess.PIPE)
    settled=0
    try:
        for i in range(310):
            status=page.evaluate("draw=>window.step(draw)",video)
            settled=settled+1 if status[0]==10 else 0
            if i%50==0 or settled==20:print(i,status,flush=True)
            if video:
                if i in (11,31,78) or settled==20:
                    page.screenshot(path=str(ui.parent/'build'/('team-'+str(i)+'.png')))
                proc.stdin.write(page.screenshot(type='jpeg',quality=94))
            if settled==20:break
    finally:
        if video:
            proc.stdin.close()
            assert proc.wait()==0
        browser.close()
    assert not errors and settled==20 and status[1]>0,(errors,status)
