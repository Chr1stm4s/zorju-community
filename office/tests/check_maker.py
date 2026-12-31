"""Exercise the maker in the WebView frontend. Pass --local for real local inference."""
from pathlib import Path
import sys,tempfile,json,time,contextlib
from unittest.mock import Mock,patch
from playwright.sync_api import sync_playwright
base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base))
import engine,maker,motion
auto='--auto' in sys.argv
rush='--rush' in sys.argv
aisle='--aisle' in sys.argv or rush
shots=base/'build'/('making' if '--local' in sys.argv else 'making-fixture')
if auto:shots=base/'build'/('living' if '--local' in sys.argv else 'using-fixture')
if '--local' in sys.argv:shots=base/'build'/('auto821' if auto else 'studio821')
if '--repair' in sys.argv:shots=base/'build'/('grip821' if '--local' in sys.argv else 'shape-fixture')
if '--out' in sys.argv:shots=Path(sys.argv[sys.argv.index('--out')+1])
shots.mkdir(parents=True,exist_ok=True)
def example_motion(model,name,parts,*args,feedback=''):
    if '--verify' in sys.argv:
        # Demand a grip on the low support first. On receiving feedback, touch
        # the exposed sphere instead. Rendering, collision checks and IPC are real.
        target=1 if feedback else 0
        frames=[dict(ms=650,left=[target,0,0,0],right=[target,0,0,0],
                     body=[10,i,5],look=[14,i]) for i in (-5,0,5)]
        keys=[dict(ms=650,rotation=[0,i,0],shift=[0,0,0],glow=25,hue=175) for i in (12,24,36)]
        if not feedback:keys[0]['shift'][1]=-22
        return motion.validate(dict(action='จับหมุน',description='ขยับมือ',support='floor',cycles=1,
                               frames=frames,tracks=[dict(part=target,pivot=[0,0,0],keys=keys)]),len(parts))
    frames=[dict(ms=950,left=[-i*9,3,0],right=[i*9,12,-3],body=[3*i,8,15],
                 look=[4,5],spin=i*25,lift=i*2,glow=22*i,hue=70*i) for i in range(4)]
    return motion.validate(dict(action='หมุนปุ่ม',description='หมุนปุ่มปรับแสง',support='floor',
        part=1,axis='z',cycles=2,frames=frames),len(parts))
with tempfile.TemporaryDirectory() as directory,sync_playwright() as api,contextlib.ExitStack() as cleanup:
    if '--local' not in sys.argv:cleanup.enter_context(patch.object(motion,'compose',side_effect=example_motion))
    if '--verify' in sys.argv:
        import rehearsal
        assert '--local' not in sys.argv
        cleanup.enter_context(patch.object(rehearsal.redesign,'rebuild',side_effect=AssertionError('unexpected rebuild')))
        cleanup.enter_context(patch.object(rehearsal,'see',return_value=None))
        def choose(model,item,clip,measurements,issues,history,goal):
            if '--repair' not in sys.argv:return dict(action='rewrite',lean=0)
            if len(history)<13:return dict(action='stance',turn=1,distance=0,lean=0)
            return dict(action='reshape',part=5,move=[0,-15,0],scale=[22,20,100],tilt=0,lean=0)
        cleanup.enter_context(patch.object(rehearsal,'decide',side_effect=choose))
    repairs=[]
    events=[]
    def emit(event,**data):
        if event=='motionTrial' and '--local' in sys.argv:
            # Keep generated geometry and motion for reproducing failed trials in this isolated test.
            (shots/(data['token']+'.json')).write_text(json.dumps(data['item'],ensure_ascii=False),encoding='utf8')
        if event in ('motionProgress','decorStatus'):print(event,data,flush=True)
        if event in ('layoutChoice','layoutRepaired'):
            print(event,data,flush=True)
            if event=='layoutRepaired':repairs.append(data)
        events.append(dict(event=event,**data))
    office=engine.Office(Path(directory),emit)
    cleanup.callback(office.db.close)
    office.available=['qwen3.5:9b']
    office.voices=Mock()
    if rush:
        from check_ten import names
        office.configure(dict(owner='ผู้ทดสอบ',first=names[0],model=office.available[0],parallel=10,office='บ้านใบไม้'))
        for name in names[1:]:office.hire(name,'เขียนคู่มือ')
    else:
        office.recruit(dict(initial=True,office='บ้านใบไม้',name='ใบชา',look=0,avatar=1,model=office.available[0],skill='ออกแบบ',compute='local'))
    if '--team' in sys.argv:
        office.recruit(dict(name='มิน',look=1,avatar=2,model=office.available[0],skill='อ่าน',compute='local'))
    events.clear()
    browser=api.chromium.launch(channel='msedge',headless=True,args=['--enable-unsafe-swiftshader'])
    page=browser.new_page(viewport={'width':1324,'height':830})
    page.set_default_timeout(12000)
    errors=[]
    page.on('pageerror',lambda err:(errors.append(str(err)),print(err)))
    def route(r):
        name=r.request.url.split('/')[-1] or 'index.html'
        if aisle and name=='room.js':
            source=(base/'ui'/name).read_text('utf8')
            if rush:
                source=source.replace('requestAnimationFrame(tick)','').replace('render.render(scene,camera);','')
            return r.fulfill(body=source+'\nexport {walkingLane,people,seats,tick,latest,render,scene,camera,passage}',content_type='text/javascript')
        if (base/'ui'/name).is_file():r.fulfill(path=str(base/'ui'/name))
        else:r.abort()
    page.route('https://office.zorju.invalid/**',route)
    page.add_init_script("""window.chrome.webview={addEventListener:(k,f)=>window.receive=f,postMessage:x=>window.submitNative(JSON.parse(x))}""")
    def drain():
        while events:page.evaluate('e=>window.receive({data:e})',events.pop(0))
    def command(m):
        op=m['op']
        if op=='motionResult' and m.get('result'):
            from base64 import b64decode
            result=m['result']
            (shots/(m['token']+'.jpg')).write_bytes(b64decode(result['image']))
            print('trial', {k:v for k,v in result.items() if k!='image'},flush=True)
        if op in ('hello','refresh'):office.state()
        elif op.startswith('layout'):
            if op=='layoutSuggest':
                if aisle:assert m.get('aisle') in ('cat','globe'),m
                print('alternatives',m['options'],flush=True)
            office.dispatch(m)
        elif op.startswith('decor') or op in ('objectUse','motionResult'):office.dispatch(m)
        elif op in ('animateObject','makeObject','storeObject','setDesk','dropObject'):office.dispatch(m)
        drain()
    page.expose_function('submitNative',command)
    def shot(name):
        page.wait_for_timeout(400)
        page.screenshot(path=str(shots/(name+'.png')))
    def create(prompt,name,shotname):
        page.fill('#idea',prompt)
        page.click('#invent')
        end=time.time()+580
        while not page.is_visible('#saveArt') and time.time()<end:
            page.wait_for_timeout(150)
            drain()
            if not page.is_disabled('#invent') and not page.is_visible('#saveArt'):
                raise AssertionError(page.inner_text('#makeStatus'))
        page.fill('#artName',name)
        shot(shotname)
        print('preview',name,page.inner_text('#objectTag'),flush=True)
        page.click('#saveArt')
        page.wait_for_selector('#placeArt')
    if auto:
        if '--local' not in sys.argv:
            import habitat
            proposal=cleanup.enter_context(patch.object(habitat,'propose',return_value=dict(
                use='light',name='ดาว',zone='desk',reason='อ่านหนังสือได้สบาย',brief='lamp')))
            cleanup.enter_context(patch.object(maker,'design',return_value=[
                dict(shape='cylinder',size=[10,32,10],center=[0,16,0],color='#c58c4a',tilt=0),
                dict(shape='sphere',size=[24,21,24],center=[0,42,0],color='#fbcb65',tilt=0)]))
        page.add_init_script("const periodic=window.setInterval;window.setInterval=(fn,ms,...args)=>periodic(fn,ms===45000?1500:ms,...args)")
    if '--repair' in sys.argv:
        source=Path(sys.argv[sys.argv.index('--repair')+1])
        original=json.loads(source.read_text(encoding='utf8'))
        office.set('objects',{'art1':original})
    if '--room-repair' in sys.argv:
        if '--offline' in sys.argv:
            cleanup.enter_context(patch('life.choose_layout',side_effect=TimeoutError()))
        elif '--local' not in sys.argv:
            cleanup.enter_context(patch('life.choose_layout',return_value=1))
        frames=[dict(ms=900,left=[-1,0,0,0],right=[-1,0,0,0],body=[0,0,0],look=[0,0])]
        keys=[dict(ms=1,rotation=[0,0,0],shift=[x,0,0],glow=0,hue=0) for x in [60,0]]
        clip=motion.validate(dict(action='เลื่อน',description='ดึงถาด',cycles=1,support='floor',
            frames=frames,tracks=[dict(part=1,pivot=[0,0,0],keys=keys)]),2)
        def block(y,h,color):
            return dict(shape='round',size=[100,h,65],center=[0,y,0],tilt=0,color=color)
        objects=dict(art1=dict(name='ถาดเลื่อน',use='motion',size='medium',motion=clip,
                       parts=[block(23,46,'#985433'),block(51,9,'#ffb844')]),
                     art2=dict(name='ตู้ไม้',size='medium',use='admire',parts=[block(32,64,'#408f8a')]))
        old=dict(art1=[-.9,1.1,0],art2=[.9,1.1,0])
        if aisle:
            old=dict(cat=[-1.05,1.8,0],globe=[1.05,1.8,0])
            if rush:old=dict(cat=[-1.05,6.6,0],globe=[1.05,6.6,0])
            objects={}
        office.set('objects',objects)
        office.set('floorPlan',old)
        office.set('autoDecor','--manual' not in sys.argv)
        office.set('decorDay',__import__('datetime').date.today().isoformat())
    page.goto('https://office.zorju.invalid/')
    if '--room-repair' in sys.argv:
        page.wait_for_selector('body.ready')
        def stations():
            return page.evaluate("async()=> (await import('./layout.js')).stations().map(p=>p.id)")
        assert not stations(),stations()
        expected=[] if aisle else sorted(old)
        if rush:
            def commute():
                result=page.evaluate("""async()=>{
                    const {latest,sync,tick,people,seats,passage,render,scene,camera}=await import('./room.js');
                    const crew=latest.people.map(p=>({actor:p.name,job:1,phase:'เขียนเอกสาร'}));
                    sync({...latest,crew});
                    let waits=0;
                    for(let t=50;t<=28000;t+=50){
                        tick(t);
                        waits+=people.filter(a=>a.label.dataset.avoid==='wait').length
                    }
                    render.render(scene,camera);
                    const seated=people.filter((a,i)=>a.pose>.95&&Math.hypot(a.node.position.x-seats[i].x,a.node.position.z-seats[i].z)<.1).length;
                    return {seated,waits,agreements:passage.exchanges}
                }""")
                print('Commute',result,flush=True)
                assert result['seated']==10 and result['agreements']>0
                return result
            before=commute()
        elif aisle:
            # Repeat a traversal through the same narrow gap. Measure how many
            # locations across the lane are usable before and after the move.
            def clearance(visit):
                return page.evaluate("""async visit=>{
                    const {walkingLane,people}=await import('./room.js');
                    const {observeWalk,requestRepair}=await import('./layout.js');
                    const walker={node:{position:{x:0,z:1.8}}};
                    if(visit){
                        for(const t of [1,4,7]){
                            observeWalk(walker,'clear',{x:0,z:0},t,.05,people,walkingLane,false);
                            requestRepair(false);
                        }
                    }
                    return Array.from({length:11},(_,i)=>walkingLane((i-5)*.23,1.8)).filter(Boolean).length
                }""",visit)
            before=clearance(True)
            assert not repairs
        shot('held')
        if '--manual' in sys.argv:
            page.click('#settings')
            page.click('#arrange')
            page.click('#saveFloor')
            assert page.is_visible('#saveFloor') and 'อาจชนกัน' in page.inner_text('#floorHint')
            page.click('#repairFloor')
            assert not page.is_disabled('#undoFloor')
            page.click('#undoFloor')
            page.click('#saveFloor')
            assert page.is_visible('#saveFloor') and 'อาจชนกัน' in page.inner_text('#floorHint')
            page.click('#repairFloor')
            page.click('#saveFloor')
            page.wait_for_selector('#prefs[open]')
            assert not repairs and not errors and office.get('floorPlan')!=old
            assert sorted(stations())==expected
            print('Manual repair, undo and save OK')
            sys.exit(0)
        deadline=time.monotonic()+155
        while not repairs and not errors and time.monotonic()<deadline:
            page.wait_for_timeout(150)
            drain()
        assert not errors and repairs,errors
        assert repairs[0]['model']==(None if '--offline' in sys.argv else office.available[0]),repairs
        new=office.get('floorPlan')
        assert new.keys()==old.keys() and sum(old[k]!=new[k] for k in old)==1,new
        assert sorted(stations())==expected
        shot('repaired')
        page.reload()
        page.wait_for_selector('body.ready')
        assert sorted(stations())==expected and office.get('floorPlan')==new
        assert not errors,errors
        if rush:
            after=commute()
            assert after['waits']<before['waits']
            shot('after-commute')
        elif aisle:
            after=clearance(False)
            print('Clear lane samples',before,'->',after)
            assert after>before
        print('Verified saved placement after reload',new)
        sys.exit(0)
    if '--repair' in sys.argv:
        page.click('#settings')
        page.click('#openMaker')
        page.click('#testMotion')
        end=time.time()+1200
        while time.time()<end:
            page.wait_for_timeout(120)
            drain()
            if page.is_visible('#trialView') and not (shots/'trial.png').exists():shot('trial')
            if not page.is_disabled('#testMotion'):break
        item=office.get('objects')['art1']
        if item['motion']['id']==original['motion']['id']:raise AssertionError(page.inner_text('#makeStatus'))
        report=item['motion']['review']
        print('passed',item['motion']['action'],report,flush=True)
        assert report['frames']>0 and not errors
        if '--verify' in sys.argv:
            assert report['attempts']>13 and report['reshaped']==[5] and item['parts'][5]!=original['parts'][5]
            page.reload()
            page.wait_for_selector('.label')
            page.click('#settings')
            page.click('#openMaker')
            assert 'ปรับรูปทรง' in page.inner_text('#motionInfo')
            print('shape repair and reload OK')
        (shots/'repaired.json').write_text(json.dumps(item),encoding='utf8')
        shot('rehearsed')
        browser.close()
        sys.exit(0)
    if auto:
        # Let the real browser timer initiate a proposal without any owner action.
        end=time.time()+1500
        while not office.get('floorPlan') and time.time()<end:
            page.wait_for_timeout(200)
            drain()
            if office.habitat.retry and not office.get('floorPlan'):
                raise AssertionError(office.habitat.status())
        key,item=next(iter(office.get('objects').items()))
        print('automatic placement',item['name'],item['designer'],item['use'],item['zone'],
              len(item['parts']),office.get('floorPlan')[key],flush=True)
        def visit(action):
            page.wait_for_selector('.label[data-use="'+action+'"]',timeout=32000)
            assert page.locator('[data-furniture]').count()==1
            if action=='motion':
                page.wait_for_selector('.label[data-frame]:not([data-frame="0"])',timeout=9500)
            page.wait_for_timeout(1200)
            shot(action)
            print('interaction OK',action,flush=True)
        assert item['use']=='motion'
        if '--verify' in sys.argv:assert item['motion']['review']['attempts']>=2
        if '--local' in sys.argv:assert item['motion']['review']['frames']>0
        if '--local' in sys.argv:(shots/'item.json').write_text(json.dumps(item),encoding='utf8')
        print('clip',item['motion']['action'],item['motion']['support'],len(item['motion']['frames']),flush=True)
        visit(item['use'])
        if '--team' in sys.argv:
            page.wait_for_selector('.label[data-use]:has-text("มิน")',timeout=38000)
            assert page.locator('[data-furniture]').count()==1
            assert not errors,errors
            print('second employee took a turn')
            if '--local' not in sys.argv:
                for use,zone in [('sit','window'),('read','entry'),('water','lounge')]:
                    proposal.return_value.update(use=use,zone=zone)
                    office.set('decorDay','yesterday')
                    office.habitat.retry=0
                    count=len(office.get('floorPlan'))
                    end=time.time()+15
                    while time.time()<end and len(office.get('floorPlan'))==count:
                        page.wait_for_timeout(200)
                        drain()
                    assert len(office.get('floorPlan'))==count+1,office.habitat.status()
                assert [s['designer'] for s in office.get('objects').values()]==['ใบชา','มิน']*2
                shot('four')
                print('four days OK',list(office.get('floorPlan').values()))
                assert not errors,errors
            browser.close()
            sys.exit(0)
        office.emit('camera',near=True,name='ใบชา')
        drain()
        page.wait_for_timeout(1300)
        shot('close')
        page.click('#settings')
        page.click('#openMaker')
        assert page.input_value('#objectUse')=='motion'
        page.wait_for_timeout(1550)
        page.wait_for_timeout(800)
        shot('studio')
        if '--local' not in sys.argv:
            old=item['motion']['id']
            page.click('#composeMotion')
            for n in range(100):
                page.wait_for_timeout(100)
                drain()
                if office.get('objects')[key]['motion']['id']!=old:break
            assert office.get('objects')[key]['motion']['id']!=old
        page.uncheck('#autoDecor')
        page.wait_for_selector('#decorNote:has-text("ปิดการสร้าง")')
        assert not office.get('autoDecor')
        page.click('#exitMaker')
        page.reload()
        visit(item['use'])
        if '--all' in sys.argv:
            for use in ['sit','read','water','light','drink','admire']:
                page.click('#settings')
                page.click('#openMaker')
                page.select_option('#objectUse',use)
                assert office.get('objects')[key]['use']==use
                page.click('#exitMaker')
                page.reload()
                visit(use)
        office.sql("INSERT INTO jobs(staff,brief,kind,state,detail) VALUES('ใบชา','test','text','run','test')")
        office.state()
        drain()
        page.wait_for_selector('.label[data-use]',state='detached')
        assert not errors,errors
        print('job interruption OK')
        browser.close()
        sys.exit(0)
    page.click('#settings')
    page.click('#openMaker')
    if '--kinetic' in sys.argv:
        assert '--local' in sys.argv
        page.select_option('#artMethod','kinetic')
        create(sys.argv[sys.argv.index('--kinetic')+1],'กลไกแสงดาว','kinetic')
        item=next(iter(office.get('objects').values()))
        (shots/'generated.json').write_text(json.dumps(item,ensure_ascii=False),encoding='utf8')
        score=item['motion']
        assert len(score['mechanism']['groups'])>=2 and score['review']['grips'] and not errors
        print('kinetic creation OK',score['review'])
        browser.close()
        sys.exit(0)
    if '--local' in sys.argv:
        create('วงล้อหมุนเสี่ยงโชคบนแท่นไม้ สีสดใส มีปุ่มหมุนตรงกลาง','วงล้อนำโชค','wheel')
    else:
        fixture=[dict(shape='box',size=[8,2,8],center=[0,1,0],color='#d45345',tilt=0),
                 dict(shape='sphere',size=[4,4,4],center=[0,4,0],color='#dfab52',tilt=0)]
        with patch.object(maker,'design',return_value=fixture):create('red box','ชิ้นทดลอง','fixture')
    page.click('#giftArt')
    assert page.input_value('#deskStyle')=='auto'
    assert 'สร้างสรรค์' in page.inner_text('#deskSummary')
    page.select_option('#deskStyle','quiet')
    assert 'หนังสือ' in page.inner_text('#deskSummary')
    page.select_option('#deskStyle','creative')
    shot('desk')
    page.click('#saveDesk')
    page.wait_for_selector('#makeStatus:has-text("เรียบร้อย")')
    assert office.get('deskArt')['1'] in office.get('objects')
    page.click('#makeTab')
    if '--local' in sys.argv:
        create('ตู้หนังสือทรงบ้านไม้หลังคาจั่วสีเขียวมิ้นต์ มีหนังสือสีรุ้งเรียงอยู่ มีฐานไม้เตี้ย','ตู้บ้านมิ้นต์','house')
    page.click('#placeArt')
    page.wait_for_selector('#saveFloor')
    assert page.input_value('#piece').startswith('art'),page.inner_text('#floorHint')
    page.click('#saveFloor')
    page.wait_for_selector('#prefs[open]')
    assert any(key in office.get('objects') for key in office.get('floorPlan'))
    page.reload()
    page.wait_for_selector('.label')
    shot('placed')
    page.click('#settings')
    page.click('[aria-label="จัดโต๊ะให้ ใบชา"]')
    assert page.input_value('#deskStyle')=='creative'
    assert page.input_value('#deskGift')==office.get('deskArt')['1']
    assert not errors,errors
    print('maker OK')
    browser.close()
