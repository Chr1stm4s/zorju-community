"""Replay physically verified examples on real avatar meshes in headless Edge."""
from pathlib import Path
import json
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[1]
fixtures=root/'tests'/'fixtures'
with sync_playwright() as api:
    browser=api.chromium.launch(channel='msedge',headless=True,args=['--enable-unsafe-swiftshader'])
    page=browser.new_page()
    errors=[]
    page.on('pageerror',lambda error:errors.append(str(error)))
    def route(request):
        path=root/'ui'/(request.request.url.split('/')[-1] or 'index.html')
        if path.is_file():request.fulfill(path=str(path))
        else:request.abort()
    page.route('https://office.zorju.invalid/**',route)
    page.goto('https://office.zorju.invalid/')
    def check(spec):
        result=page.evaluate("""async spec=>{
          const {rehearse}=await import('./rehearsal.js');
          const {image,...stats}=await rehearse(spec,{avatar:1,look:0});
          return stats
        }""",spec)
        print(spec['name'],result,flush=True)
        assert result['meshes']>30 and not errors
        return result
    seat=dict(name='seat',size='medium',use='motion',
              parts=[dict(shape='round',center=[0,20,0],size=[40,40,40],tilt=0,color='#eab765')],
              motion=dict(version=2,action='sit',support='seat',cycles=1,tracks=[],
                          frames=[dict(ms=700,left=[-1,0,0,0],right=[-1,0,0,0],body=[0,0,0],look=[0,0])]))
    assert not check(seat)['bad']
    for name in ['tower','house','sun','garden']:
        obj=json.loads((fixtures/(name+'-rebuilt.json')).read_text(encoding='utf8'))
        clip=obj['motion']
        obj['stance']={k:clip['review'][k] for k in ('angle','offset','lean')}
        stats=check(obj)
        assert not stats['bad'] and stats['paired'] and stats['miss']==0
        effect=clip['mechanism']
        if 'groups' in effect:
            assert stats['subframes']>0
            assert len(effect['groups'])==4 and effect['groups'][-1]['lift']>=20
            signs={g['rotation']>0 for g in effect['groups'] if g['rotation']}
            assert signs=={True,False}
            # Right amplitude but reversed rotation must fail too.
            reverse=effect['groups'][0]['parts']
            for track in clip['tracks']:
                if track['part'] in reverse:
                    for key in track['keys']:key[2]*=-1
            assert check(obj)['mechanismMissing']
        else:
            assert abs(effect['rotation'])>=90 if name=='tower' else effect['lift']>=10
        for track in clip['tracks']:
            if track['part'] in effect['parts']:
                for key in track['keys']:key[2]=key[5]=0
        broken=check(obj)
        assert broken['bad'] and broken['mechanismMissing']
    browser.close()
