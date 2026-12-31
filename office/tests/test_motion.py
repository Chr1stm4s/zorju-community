"""The model may invent an activity, but its output is never executable."""
import json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine,habitat,maker,motion,work

PARTS=[dict(shape='box',size=[10,40,10],center=[0,20,0],tilt=0,color='#684300'),
       dict(shape='sphere',size=[40,24,40],center=[0,52,0],tilt=0,color='#ffc300')]

def idea():
    return dict(action='บิดวงแหวน',description='บิดวงแหวนเรียงสีให้ตรงกัน',support='floor',
                axis='y',cycles=2,part=1,frames=[
                    dict(ms=800,left=[-i*7,5,0],right=[i*8,0,-4],body=[12,i,8],look=[10,0],
                         lift=2,spin=i*45,glow=i*15,hue=i*90) for i in range(4)])

class Choreography(unittest.TestCase):
    def test_free_activity_and_bounded_duration(self):
        obj=idea()
        obj['frames']*=2
        for f in obj['frames']:f['ms']=1800
        clip=motion.validate(obj,2)
        self.assertEqual(clip['cycles'],1)
        self.assertNotIn(clip['action'],habitat.ACTIONS)
        self.assertEqual(clip['frames'][3]['spin'],135)

    def test_invalid_values_and_code_rejected(self):
        for change in [dict(axis='javascript:'),dict(part=-1),dict(part=2),dict(script='return 1'),
                       dict(support='air'),dict(cycles=99),dict(frames=[]),dict(action='')]:
            with self.subTest(change=change),self.assertRaises(ValueError):
                motion.validate(dict(idea(),**change),2)
        for change in [dict(ms=True),dict(ms=0),dict(left=[0,0]),dict(spin=float('nan')),
                       dict(right=[0,0,float('inf')]),dict(glow=101),dict(hue=-1),dict(look=['a',0])]:
            obj=idea()
            obj['frames'][0].update(change)
            with self.subTest(change=change),self.assertRaises(ValueError):motion.validate(obj,2)
        obj=idea()
        obj['frames']=[obj['frames'][0]]*5
        with self.assertRaises(ValueError):motion.validate(obj,2)

    def test_local_generation_retries_once_and_skips_support(self):
        self.assertEqual(motion.candidates(PARTS),[1])
        with patch.object(work,'models',return_value=['local']),patch.object(work,'check_queue') as guard,patch.object(work,'api') as api:
            api.side_effect=[{'message':dict(content=json.dumps(dict(idea(),part=0)))},
                             {'message':dict(content=json.dumps(idea()))}]
            result=motion.compose('local','วงแหวน',PARTS)
            self.assertEqual(result['part'],1)
            self.assertEqual(guard.call_count,2)
            endpoint,request=api.call_args.args
            self.assertEqual(endpoint,work.OLLAMA+'/api/chat')
            self.assertEqual(request['format']['properties']['part']['enum'],[1])
            self.assertIn('วงแหวน',request['messages'][1]['content'])
            with self.assertRaises(work.Blocked):motion.compose('remote','a',PARTS)
            with self.assertRaises(work.Blocked):motion.compose('local','a',PARTS,current=lambda:False)
            self.assertEqual(api.call_count,2)

class Library(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.o=engine.Office(Path(tmp.name),Mock())
        self.addCleanup(self.o.db.close)
        self.o.state=Mock()
        self.o.available=['local']
        self.clip=motion.validate(idea(),len(PARTS))
        self.compose=self.enterContext(patch.object(motion,'compose',return_value=self.clip))
        self.enterContext(patch.object(maker,'design',return_value=PARTS))
        self.enterContext(patch.object(maker.threading,'Thread',side_effect=lambda target,daemon:Mock(start=target)))

    def make(self):
        self.o.dispatch(dict(op='makeObject',model='local',brief='วงแหวนสี'))
        draft=self.o.maker.draft
        self.o.dispatch(dict(op='storeObject',id=draft['id'],name='ลองเล่น',size='medium',motion={'script':1}))
        return draft['id']

    def test_new_item_is_animated_and_legacy_override_reversible(self):
        key=self.make()
        for use in ['motion','read','motion']:
            self.o.dispatch(dict(op='objectUse',id=key,use=use))
            item=self.o.get('objects')[key]
            self.assertEqual(habitat.action(item),use)
            self.assertEqual(item['motion'],self.clip)

    def test_old_object_can_be_animated_without_changing_geometry(self):
        self.o.set('objects',{'art':dict(name='วงแหวน',parts=PARTS,size='small')})
        self.o.dispatch(dict(op='animateObject',id='art',model='local'))
        item=self.o.get('objects')['art']
        self.assertEqual(item['motion'],self.clip)
        self.assertEqual(item['parts'],PARTS)

    def test_failed_regeneration_preserves_work(self):
        key=self.make()
        before=self.o.get('objects')
        self.compose.side_effect=work.Blocked('hold')
        self.o.dispatch(dict(op='animateObject',id=key,model='local'))
        self.assertEqual(self.o.get('objects'),before)
        self.assertFalse(self.o.maker.active)

    def test_stale_result_discarded(self):
        key=self.make()
        def drop(*args):
            self.o.dispatch(dict(op='dropObject',id=key))
            return self.clip
        self.compose.side_effect=drop
        self.o.dispatch(dict(op='animateObject',id=key,model='local'))
        self.assertNotIn(key,self.o.get('objects'))

    def test_without_motion_manual_object_is_still_saved(self):
        self.compose.side_effect=work.Blocked('hold')
        key=self.make()
        self.assertNotIn('motion',self.o.get('objects')[key])
        self.o.dispatch(dict(op='objectUse',id=key,use='motion'))
        self.assertNotEqual(self.o.get('objects')[key]['use'],'motion')
