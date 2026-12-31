import contextlib,json,sys,time,unittest,tempfile
from pathlib import Path
from unittest.mock import Mock,patch
from urllib.parse import urlparse,parse_qs
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import life,engine

class LifeTests(unittest.TestCase):
    def test_only_known_parts(self):
        for code in ('ZJ1-R-1234','ZJ1-C-777','ZJ1-P-0000012','ZJ1-X-120','http://example.org','ZJ1-C-111\nrun','ZJ1-P-31261',None):
            self.assertIsNone(life.unpack(code))
        self.assertEqual(life.unpack('ZJ1-C-426'),dict(accessory=4,outfit=2,look=6))
        self.assertEqual(life.unpack('ZJ1-R-5313'),dict(theme=5,view=3,floor=1,decor=3))

    def test_public_catalog(self):
        data=json.loads((Path(__file__).resolve().parents[2]/'workshop/gallery.json').read_text('utf8'))
        for row in data:self.assertIsNotNone(life.unpack(row['code']))
        with patch.object(life,'fetch',side_effect=[OSError(),data]):
            self.assertEqual(len(life.community()['cards']),len(data))

    def test_github_draft_round_trip(self):
        url=urlparse(life.share_url('ZJ1-R-5313','ห้องริมเขา'))
        self.assertEqual(url.netloc,'github.com')
        draft={k:v[0] for k,v in parse_qs(url.query).items()}
        self.assertEqual(set(draft),{'title','body'})
        draft['user']=dict(login='sample')
        self.assertEqual(life.gallery([draft,dict(draft,pull_request={}),dict(draft,body='invalid')]),
                         [dict(title='ห้องริมเขา',code='ZJ1-R-5313',author='sample')])
        with self.assertRaises(ValueError):life.share_url('ZJ1-R-5313','untrusted&body=extra')

    def test_rain_and_freshness(self):
        row=dict(icaoId='VTBS',wxString='-TSRA',obsTime=int(time.time()))
        self.assertTrue(life.observation([row],'VTBS')['raining'])
        row['wxString']=None
        self.assertFalse(life.observation([row],'VTBS')['raining'])
        row['obsTime']-=7300
        with self.assertRaises(ValueError):life.observation([row],'VTBS')
        self.assertFalse(life.valid_sky(dict(rain='live',light='auto',station='VTBS&x')))
        office=Mock()
        office.get.return_value=dict(rain='off',light='auto',station='VTBS')
        with patch.object(life.threading,'Thread') as worker:
            life.Life(office).dispatch(dict(op='weather'))
            worker.assert_not_called()

    def test_bound_layout(self):
        rows=[dict(id=1)]
        self.assertTrue(life.valid_layout(dict(desk1=[2.5,-2,3],cup=[0,0,0]),rows))
        for bad in [dict(desk2=[0,0,1]),dict(cat=[0,0,4]),dict(left=[float('nan'),1,2]),dict(sofa=[0,2]),dict(file=['a','b',0])]:
            self.assertFalse(life.valid_layout(bad,rows))

    def test_room_repair_is_token_bound_and_never_replaces_a_newer_plan(self):
        with tempfile.TemporaryDirectory() as root,contextlib.ExitStack() as stack:
            office=engine.Office(Path(root),Mock())
            stack.callback(office.db.close)
            office.state=Mock()
            office.sql("INSERT INTO people(name,look,skill,model) VALUES('A','0','design','local:4b')")
            office.available=['local:4b']
            floor=dict(cup=[0,1,0])
            options=[dict(cup=[1,1,0]),dict(cup=[2,2,2])]
            office.set('floorPlan',floor)
            def suggest(plans=options,aisle=None):
                with patch.object(life.threading,'Thread') as worker,patch.object(life,'choose_layout',return_value=1):
                    office.dispatch(dict(op='layoutSuggest',token='plan',before=floor,options=plans,aisle=aisle))
                    if worker.called:worker.call_args.kwargs['target']()
            def apply(token='plan'):
                office.dispatch(dict(op='layoutApply',token=token,data={'cup':[9,9,0]}))
                return office.get('floorPlan')
            suggest([{}])
            self.assertEqual(apply(),floor)
            suggest()
            self.assertEqual(apply('wrong'),floor)
            office.set('floorPlan',options[0])
            self.assertEqual(apply(),options[0])
            office.set('floorPlan',floor)
            suggest()
            office.set('autoDecor',False)
            self.assertEqual(apply(),floor)
            office.set('autoDecor',True)
            suggest()
            self.assertEqual(apply(),options[1])
            office.set('floorPlan',floor)
            self.assertEqual(apply(),floor)

            for bad,key in [(dict(desk1=[2,1,0]),'desk1'),
                            (dict(floor,cat=[2,1,0]),'cat'),
                            (dict(cup=[1,1,0],desk1=[2,1,0]),'desk1')]:
                suggest([bad],key)
                self.assertEqual(apply(),floor)
            moved=dict(floor,desk1=[2,1,0])
            suggest([moved],'desk1')
            self.assertEqual(apply(),moved)

    def test_layout_model_can_only_select_an_index(self):
        for bad in ('{"index":-1}','{"index":true}','{"index":2}'):
            with patch.object(life.work,'check_queue'),patch.object(life.work,'api',return_value={'message':{'content':bad}}):
                with self.assertRaises(ValueError):life.choose_layout('local',{}, {},[{},{}])

    def test_updates_dont_change_jobs(self):
        with tempfile.TemporaryDirectory() as root:
            office=engine.Office(Path(root),Mock())
            office.state=Mock()
            office.sql("INSERT INTO people(name,look,skill,model) VALUES('A','0','design','local:4b')")
            office.sql("INSERT INTO jobs(staff,brief,state) VALUES('A','sample','run')")
            jobs=office.jobs()
            plan=dict(desk1=[2,-2,0])
            office.dispatch(dict(op='layoutSave',data=plan))
            office.dispatch(dict(op='layoutSave',data={'desk0':[]}))
            self.assertEqual(office.get('floorPlan'),plan)
            life.mood(office,1,'quiet')
            self.assertEqual(office.get('dressModes'),{'1':'quiet'})
            self.assertEqual(office.jobs(),jobs)
            self.assertEqual(office.people()[0]['model'],'local:4b')
            office.db.close()
