"""Exercise the maker in the WebView frontend. Pass --local for real local inference."""
from pathlib import Path
import sys,tempfile,json,time,contextlib
from unittest.mock import Mock,patch
from playwright.sync_api import sync_playwright
base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base))
import engine,maker
shots=base/'build'/('making' if '--local' in sys.argv else 'making-fixture')
shots.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory() as directory,sync_playwright() as api,contextlib.ExitStack() as cleanup:
    events=[]
    def emit(event,**data):events.append(dict(event=event,**data))
    office=engine.Office(Path(directory),emit)
    cleanup.callback(office.db.close)
    office.available=['qwen3.5:9b']
    office.voices=Mock()
    office.recruit(dict(initial=True,office='บ้านใบไม้',name='ใบชา',look=0,avatar=1,model=office.available[0],skill='ออกแบบ',compute='local'))
    events.clear()
    browser=api.chromium.launch(channel='msedge',headless=True,args=['--enable-unsafe-swiftshader'])
    page=browser.new_page(viewport={'width':1324,'height':830})
    page.set_default_timeout(12000)
    errors=[]
    page.on('pageerror',lambda err:(errors.append(str(err)),print(err)))
    def route(r):
        name=r.request.url.split('/')[-1] or 'index.html'
        if (base/'ui'/name).is_file():r.fulfill(path=str(base/'ui'/name))
        else:r.abort()
    page.route('https://office.zorju.invalid/**',route)
    page.add_init_script("""window.chrome.webview={addEventListener:(k,f)=>window.receive=f,postMessage:x=>window.submitNative(JSON.parse(x))}""")
    def drain():
        while events:page.evaluate('e=>window.receive({data:e})',events.pop(0))
    def command(m):
        op=m['op']
        if op in ('hello','refresh'):office.state()
        elif op in ('makeObject','storeObject','setDesk','layoutSave','dropObject'):office.dispatch(m)
        drain()
    page.expose_function('submitNative',command)
    def shot(name):
        page.wait_for_timeout(400)
        page.screenshot(path=str(shots/(name+'.png')))
    def create(prompt,name,shotname):
        page.fill('#idea',prompt)
        page.click('#invent')
        end=time.time()+195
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
    page.goto('https://office.zorju.invalid/')
    page.click('#settings')
    page.click('#openMaker')
    if '--local' in sys.argv:
        create('โคมไฟรูปเห็ด หมวกเห็ดสีแดงกว้างมีจุดสีขาวบนผิว ก้านสีครีมเพรียว ตั้งบนฐานไม้แผ่นกลม','โคมเห็ดน้อย','lamp')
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
