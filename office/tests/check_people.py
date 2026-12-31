"""Exercise real Three.js office poses with deterministic frame times in Edge."""
from pathlib import Path
from playwright.sync_api import sync_playwright

ui=Path(__file__).resolve().parents[1]/'ui'
with sync_playwright() as api:
    browser=api.chromium.launch(channel='msedge',headless=True,args=['--enable-unsafe-swiftshader'])
    page=browser.new_page(viewport={'width':1324,'height':830})
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    def route(r):
        path=ui/(r.request.url.split('/')[-1] or 'index.html')
        if not path.is_file():return r.abort()
        if path.name!='room.js':return r.fulfill(path=str(path))
        # Drive the same update loop, omitting GPU redraws between assertions.
        js=path.read_text('utf8').replace('requestAnimationFrame(tick)','').replace('render.render(scene,camera);','')
        r.fulfill(body=js+'\nexport {tick,people,seats,traffic,scene,camera,render}',content_type='text/javascript')
    page.route('https://office.zorju.invalid/**',route)
    page.goto('https://office.zorju.invalid/')
    result=page.evaluate("""async()=>{
     const {sync,tick,people,seats,traffic,render,scene,camera}=await import('./room.js');
     const {conflict}=await import('./room-space.js');
     const state={prefs:{office:'Zorju'},people:Array.from({length:3},(_,i)=>({name:'Team '+i,id:i+1,avatar:i+1,look:i,skill:'design'})),jobs:[]};
     sync(state);
     const summary=()=>people.map((a,i)=>[a.node.position.x,a.node.position.z,a.pose,Math.hypot(a.node.position.x-seats[i].x,a.node.position.z-seats[i].z),a.label.dataset.avoid,a.node.visible].map(v=>typeof v==='number'?Math.round(v*100)/100:v));
     let time=0;
     const stats={},records=[];
     let intervals=0,minGap=Infinity;
     function run(count){
      for(let i=0;i<count;i++){
       tick(time+=50);
       for(const a of people){
        const action=a.label.dataset.avoid;stats[action]=(stats[action]||0)+1
       }
       if(traffic.reserved.size!==people.length)throw Error('missing person');
       for(const [j,a] of people.entries()){
        const path=traffic.reserved.get(a);
        if(!path||path.spans.length<30)throw Error('incomplete avatar');
        for(const {volume} of traffic.objects)if(conflict(path,volume))throw Error('unsafe furniture path');
        for(const b of people.slice(0,j)){
         minGap=Math.min(minGap,a.node.position.distanceTo(b.node.position));
         if(conflict(path,traffic.reserved.get(b)))throw Error('unsafe crossing')
        }
       }
       intervals++
      }
     }
     // Put two people on opposite ends of the same aisle, trading sides.
     people[0].node.position.set(-.3,0,4.37);
     people[1].node.position.set(-4.2,0,4.37);
     people[2].node.position.set(1.8,0,4.37);
     run(108);
     records.push(summary());
     const crossed=people[0].node.position.x<people[1].node.position.x;
     state.jobs=state.people.map(p=>({state:'run',staff:p.name}));sync(state);run(220);
     records.push(summary());
     const seated=people.every((a,i)=>a.pose>.95&&Math.hypot(a.node.position.x-seats[i].x,a.node.position.z-seats[i].z)<.1);
     state.jobs=[];sync(state);run(150);
     records.push(summary());
     const left=people.every((a,i)=>Math.hypot(a.node.position.x-seats[i].x,a.node.position.z-seats[i].z)>1.3);
     const smallRoomIntervals=intervals;
     state.people=Array.from({length:6},(_,i)=>({name:'Team '+i,id:i+1,avatar:i+1,look:i,skill:'design'}));
     state.jobs=state.people.map(p=>({state:'run',staff:p.name}));
     sync(state);
     traffic.reset();
     // Start a fresh team at the entrance to the expanded room.
     for(const [i,a] of people.entries()){
      a.node.position.set((i%3-1)*1.58,0,7.65-Math.floor(i/3)*1.38);
      a.goal=a.exit=null;a.pose=0
     }
     run(340);
     const six=people.every((a,i)=>a.pose>.95&&Math.hypot(a.node.position.x-seats[i].x,a.node.position.z-seats[i].z)<.1);
     records.push(summary());
     return {stats,records,smallRoomIntervals,intervals,minGap,crossed,seated,left,six}
    }""")
    print(result,errors,flush=True)
    browser.close()
    assert not errors and all(result[key] for key in ('crossed','seated','left','six')),result
