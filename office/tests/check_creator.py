"""Headless onboarding exercise with real Office persistence and a temporary profile."""
from pathlib import Path
import json,sys,tempfile
from unittest.mock import Mock
from playwright.sync_api import sync_playwright
base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base))
import engine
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
    office.available=['Small:3b','Local:9b']
    office.voices=Mock()
    def command(m):
        if m['op'] in ('hello','refresh'):office.state()
        elif m['op'] in ('recruit','configure','enroll'):office.dispatch(m)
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
    page.click('#forward')
    page.fill('#newName','ใบชา')
    page.click('#nextFace')
    page.click('#swatches button:nth-child(3)')
    page.fill('#newSkill','วาดภาพ')
    shot('character')
    page.click('#forward')
    page.click('#brains button:nth-child(2)')
    shot('brain')
    page.click('#forward')
    assert page.is_disabled('#sources button:nth-child(2)')
    shot('compute')
    page.click('#forward')
    page.wait_for_selector('#welcome',state='hidden')
    assert office.profile()['office']=='บ้านใบไม้' and office.people()[0]['model']=='Local:9b'
    assert page.locator('.label').count()==1
    page.reload()
    page.wait_for_selector('.label')
    assert not page.is_visible('#welcome')
    shot('entered')
    page.click('#settings')
    page.click('#hire')
    page.fill('#newName','ต้นกล้า')
    page.click('#forward')
    page.click('#brains button:nth-child(1)')
    page.click('#forward')
    page.click('#forward')
    page.wait_for_selector('#welcome',state='hidden')
    assert [p['model'] for p in office.people()]==['Local:9b','Small:3b']
    assert page.locator('.label').count()==2
    assert not errors,errors
    print('onboarding OK')
    browser.close()
    office.db.close()
