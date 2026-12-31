"""Headless onboarding exercise with real Office persistence and a temporary profile."""
from pathlib import Path
import json,sys,tempfile
from unittest.mock import Mock
from playwright.sync_api import sync_playwright
base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base))
import engine,model_store,atelier
shots=base/'build'/'onboarding'
shots.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory() as directory,sync_playwright() as api:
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
    events=[]
    def emit(event,**p):events.append(dict(event=event,**p))
    office=engine.Office(Path(directory),emit)
    office.available=[]
    office.voices=Mock()
    hardware=dict(ram=16,threads=8,vram=8,gpu='NVIDIA GeForce RTX 4060',free=60)
    def command(m):
        if m['op'] in ('hello','refresh'):office.state()
        elif m['op']=='catalog':emit('catalog',**model_store.recommend(hardware,office.available,not office.available))
        elif m['op']=='download':
            assert m['approved']==(not office.available)
            emit('download',name=m['name'],label='กำลังดาวน์โหลด',percent=25)
        elif m['op']=='cancelDownload':emit('download',error='หยุดการดาวน์โหลดแล้ว')
        elif m['op'] in ('recruit','configure','enroll','styleSave'):office.dispatch(m)
        elif m['op']=='inspire':
            if '--local-design' in sys.argv:
                model=atelier.smallest(atelier.work.models())
                recipe=atelier.suggest(model,m['kind'],m['brief'],m['recipe'])
                print('Local AI',model,recipe)
            else:recipe=dict(m['recipe'],hair=4,tint=5,accessory=4,outfit=2,look=3)
            emit('suggestion',token=m['token'],recipe=recipe)
        while events:page.evaluate('e=>window.receive({data:e})',events.pop(0))
    page.expose_function('submitNative',command)
    page.goto('https://office.zorju.invalid/')
    def shot(n):
        page.wait_for_timeout(550)
        page.screenshot(path=str(shots/(n+'.png')))
    page.wait_for_selector('#welcome[open]')
    assert not office.people() and page.locator('.label').count()==0
    shot('empty')
    page.keyboard.press('Escape')
    page.click('#forward')
    assert page.is_visible('#creationError')
    page.fill('#newOffice','บ้านใบไม้')
    for i in range(1,7):
        page.click(f'#themes button:nth-child({i})')
        assert page.locator('#themes [aria-pressed=true]').count()==1
    page.click('#themes button:nth-child(5)')
    shot('midnight')
    page.click('#forward')
    page.fill('#newName','ใบชา')
    for i in range(12):page.click('#nextFace')
    page.click('#nextFace')
    page.click('#swatches button:nth-child(3)')
    page.fill('#newSkill','วาดภาพ')
    shot('character')
    page.click('#forward')
    page.wait_for_selector('#brains b')
    assert '+2.1 GB' in page.inner_text('#brains')
    shot('brain')
    page.click('#brains button:first-child')
    page.wait_for_selector('#transfer')
    assert page.is_disabled('#forward')
    page.click('#cancelPull')
    page.wait_for_selector('#transfer',state='hidden')
    office.available=['Small:3b','Local:9b']
    page.click('#scanModels')
    page.click('#brains [data-name="Local:9b"]')
    page.click('#forward')
    assert page.is_disabled('#sources button:nth-child(2)')
    shot('compute')
    page.click('#forward')
    page.wait_for_selector('#welcome',state='hidden')
    assert office.profile()['office']=='บ้านใบไม้' and office.people()[0]['model']=='Local:9b'
    assert page.locator('.label').count()==1
    assert office.get('roomStyle')['theme']==4
    assert office.get('wardrobe')['1']['accessory']==2
    page.reload()
    page.wait_for_selector('.label')
    assert not page.is_visible('#welcome')
    shot('entered')
    page.click('#settings')
    page.click('#hire')
    page.fill('#newName','ต้นกล้า')
    page.click('#forward')
    page.click('#brains [data-name="Small:3b"]')
    page.click('#forward')
    page.click('#forward')
    page.wait_for_selector('#welcome',state='hidden')
    assert [p['model'] for p in office.people()]==['Local:9b','Small:3b']
    assert page.locator('.label').count()==2
    page.click('#settings')
    page.click('#getBrain')
    page.click('#library #brains button:first-child')
    page.wait_for_selector('#transfer')
    assert page.is_disabled('#acceptBrain')
    page.click('#cancelPull')
    page.wait_for_selector('#transfer',state='hidden')
    assert 'หยุด' in page.inner_text('#notice')
    page.click('#library #brains button:first-child')
    page.wait_for_selector('#transfer')
    office.available.append('qwen3.5:4b')
    office.state()
    emit('catalog',**model_store.recommend(hardware,office.available,False))
    emit('download',name='qwen3.5:4b',done=True)
    while events:page.evaluate('e=>window.receive({data:e})',events.pop(0))
    page.click('#acceptBrain')
    assert page.input_value('#model')=='qwen3.5:4b'
    page.click('#setup button[type=submit]')
    page.wait_for_selector('#prefs',state='hidden')
    page.wait_for_timeout(250)
    assert office.profile()['model']=='qwen3.5:4b'
    assert [p['model'] for p in office.people()]==['Local:9b','Small:3b']
    page.click('#settings')
    page.click('#styleRoom')
    page.click('#themes button:nth-child(2)')
    shot('sakura')
    page.keyboard.press('Escape')
    assert office.get('roomStyle')['theme']==4
    page.click('#styleRoom')
    page.click('#themes button:nth-child(3)')
    page.click('#mixRoom summary')
    page.select_option('#part-floor','2')
    page.click('#forward')
    page.wait_for_selector('#prefs[open]')
    assert office.get('roomStyle')==dict(theme=2,view=2,floor=2,decor=2)
    page.locator('#employees button').first.click()
    page.click('#mixPerson')
    page.select_option('#part-skin','2')
    page.click('#designAI summary')
    page.fill('#brief','ผมสีชมพูมัดแกละสองข้าง ใส่หูฟัง เสื้อฮู้ดสีม่วง')
    page.click('#imagine')
    page.wait_for_function("document.getElementById('part-accessory').value==='4'",timeout=55000)
    assert page.input_value('#part-hair')=='4'
    assert page.input_value('#part-tint')=='5'
    assert page.input_value('#part-skin')=='2'
    page.click('#designAI summary')
    shot('dress')
    page.click('#forward')
    page.wait_for_selector('#prefs[open]')
    assert office.get('wardrobe')['1']['accessory']==4
    assert office.people()[0]['look']=='3'
    assert [p['model'] for p in office.people()]==['Local:9b','Small:3b']
    page.reload()
    page.wait_for_selector('.label')
    shot('ocean')
    assert not errors,errors
    print('onboarding OK')
    browser.close()
    office.db.close()
