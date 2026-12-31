"""Local solid modelling and per-person desk persistence."""
import json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine,life,maker,work

BASE=dict(part='body',shape='box',center=[0,4,0],size=[12,8,9],tilt=0,color='#abcDEF')
TOP=dict(BASE,shape='cone',center=[0,12,0])

class Geometry(unittest.TestCase):
    def test_invalid_shapes_and_non_numeric_geometry(self):
        for change in [dict(shape='script'),dict(color='url(file)'),dict(tilt=True),
                       dict(center=[float('nan'),1,0]),dict(size=[-1,1,1]),dict(url='file')]:
            with self.subTest(change=change),self.assertRaises(ValueError):
                maker.validate({'parts':[BASE,dict(TOP,**change)]})
        with self.assertRaises(ValueError):
            maker.validate({'parts':[BASE]*(maker.MAX_PARTS+1)})

    def test_layers_and_contacts(self):
        layer=dict(label='wood',pattern='four_legs',size=[40,30,20],shape='box',color='#ab5620')
        parts=maker.assemble([layer,dict(layer,pattern='single',size=[48,4,24])])
        self.assertEqual(len(parts),5)
        self.assertEqual(parts[-1]['center'],[0,32,0])
        for pattern in maker.PATTERNS:
            self.assertTrue(maker.validate(dict(parts=maker.assemble([layer,dict(layer,pattern=pattern)]))))
        with self.assertRaises(ValueError):maker.assemble([layer,dict(layer,pattern='unknown')])

    def test_only_local_models_and_validated_parts(self):
        result={'message':dict(content=json.dumps({'parts':[BASE,TOP,dict(BASE,part='duplicate')]}))}
        with patch.object(work,'models',return_value=['local']),patch.object(work,'check_queue') as queue,patch.object(work,'api',return_value=result) as api:
            with self.assertRaises(work.Blocked):maker.design('missing','lamp')
            api.assert_not_called()
            rows=maker.design('local','lamp','creative',True)
            queue.assert_called_once_with(work.OLLAMA)
            endpoint,body=api.call_args.args
            self.assertEqual(endpoint,work.OLLAMA+'/api/chat')
            self.assertIn('creative',body['messages'][-1]['content'])
            self.assertEqual(len(rows),2)
            self.assertNotIn('part',rows[0])

class PersonalDesk(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.o=engine.Office(Path(directory.name),Mock())
        self.addCleanup(self.o.db.close)
        self.o.state=Mock()
        self.o.available=['local']
        self.o.voices=Mock()
        self.o.recruit(dict(initial=True,office='ห้องทดลอง',name='มิน',skill='ออกแบบ',
                            model='local',look=0,avatar=2,compute='local'))
        self.o.maker.draft=dict(id='art1',parts=[BASE,TOP])

    def test_save_only_current_draft(self):
        self.o.dispatch(dict(op='storeObject',id='art2',name='lamp',size='small'))
        self.assertFalse(self.o.get('objects',{}))
        self.o.dispatch(dict(op='storeObject',id='art1',name='lamp',size='small',parts=['fake']))
        self.assertEqual(self.o.get('objects')['art1']['parts'],[BASE,TOP])
        self.assertIsNone(self.o.maker.draft)

    def test_protect_items_on_desks_and_floor(self):
        self.o.dispatch(dict(op='storeObject',id='art1',name='lamp',size='small'))
        self.o.dispatch(dict(op='setDesk',id='art1',actor=1,mode='quiet'))
        self.assertEqual(self.o.people()[0]['desk'],'quiet')
        self.assertEqual(self.o.get('deskArt'),{'1':'art1'})
        self.o.dispatch(dict(op='dropObject',id='art1'))
        self.assertIn('art1',self.o.get('objects'))
        self.o.dispatch(dict(op='setDesk',id='',actor=1,mode='auto'))
        self.assertEqual(self.o.get('deskArt'),{})
        plan={'art1':[1,2,3]}
        self.assertFalse(life.valid_layout(plan,[]))
        self.assertTrue(life.valid_layout(plan,[],self.o.get('objects')))
        self.o.set('floorPlan',plan)
        self.o.dispatch(dict(op='dropObject',id='art1'))
        self.assertIn('art1',self.o.get('objects'))
        self.o.set('floorPlan',{})
        self.o.dispatch(dict(op='dropObject',id='art1'))
        self.assertEqual(self.o.get('objects'),{})

    def test_unregistered_object_cannot_change_desk(self):
        self.o.dispatch(dict(op='setDesk',id='not-saved',actor=1,mode='active'))
        self.assertEqual(self.o.people()[0]['desk'],'auto')

    def test_employee_can_invent_without_a_named_item(self):
        with patch.object(self.o.maker,'generate') as make:
            self.o.say('มิน ช่วยออกแบบของแต่งโต๊ะ')
            make.assert_called_once_with(dict(actor=1,brief='',voice=True))
