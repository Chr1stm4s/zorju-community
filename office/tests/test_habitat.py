"""Autonomous placement must be idle, bounded and conditional on the same room."""
import json,sys,tempfile,unittest
from datetime import date
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine,habitat,maker,work,motion

IDEA=dict(name='เพลินใจ',use='read',zone='desk',reason='ไว้อ่านช่วงพัก',brief='open shelf')
class Habitat(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.o=engine.Office(Path(tmp.name),Mock())
        self.addCleanup(self.o.db.close)
        self.o.state=Mock()
        self.o.voices=Mock()
        self.o.available=['local']
        for i,name in enumerate(['มิน','ใบชา']):
            self.o.recruit(dict(name=name,initial=i==0,office='พักใจ',skill='อ่าน',
                                compute='local',model='local',avatar=0,look=2))
        self.h=self.o.habitat
        self.proposal=self.enterContext(patch.object(habitat,'propose',return_value=IDEA))
        self.draw=self.enterContext(patch.object(maker,'design',return_value=[{},{}]))
        self.animate=self.enterContext(patch.object(motion,'compose',return_value=dict(action='ปั่นวงล้อ')))
        thread=self.enterContext(patch.object(habitat.threading,'Thread'))
        thread.side_effect=lambda target,daemon:Mock(start=target)

    def request(self):
        self.o.dispatch(dict(op='decorTick'))
        return self.h.running

    def confirm(self,key,point=(2,1,0)):
        self.o.dispatch(dict(op='decorPlace',token=key,point=list(point) if point else None))

    def test_once_per_day_and_rotate(self):
        token=self.request()
        self.assertTrue(token)
        self.assertEqual(self.request(),token)
        self.proposal.assert_called_once()
        self.confirm('other')
        self.assertFalse(self.o.get('objects'))
        self.confirm(token)
        self.confirm(token)
        self.assertEqual(self.o.get('floorPlan'),{'art'+token:[2,1,0]})
        self.assertEqual(self.o.get('objects')['art'+token]['designer'],'มิน')
        self.assertEqual(self.o.get('decorDay'),date.today().isoformat())
        self.h.retry=0
        self.assertIsNone(self.request())
        self.o.set('decorDay','yesterday')
        self.proposal.return_value=dict(IDEA,use='drink')
        second=self.request()
        self.assertIn('ปั่นวงล้อ',self.proposal.call_args.args[-1])
        self.confirm(second,(-3,2,1))
        self.assertEqual(self.o.get('objects')['art'+second]['designer'],'ใบชา')

    def test_occupied_room_and_full_catalog(self):
        objects={'art'+str(i):dict(name='ไฟ',designer='มิน') for i in range(4)}
        self.o.set('floorPlan',{key:[i,0,0] for i,key in enumerate(objects)})
        self.o.set('objects',objects)
        self.assertIsNone(self.request())
        self.o.set('floorPlan',{})
        self.o.set('objects',{str(i):dict(name='ไฟ') for i in range(maker.LIMIT)})
        self.assertIsNone(self.request())
        self.proposal.assert_not_called()

    def test_cancel_and_late_response(self):
        token=self.request()
        self.o.dispatch(dict(op='decorToggle',enabled=False))
        self.confirm(token)
        self.assertIsNone(self.request())
        self.assertFalse(self.o.get('objects'))

    def test_interrupted_by_job(self):
        token=self.request()
        self.o.sql("INSERT INTO jobs(state) VALUES('queue')")
        self.confirm(token)
        self.assertFalse(self.o.get('objects'))
        self.h.retry=0
        self.assertIsNone(self.request())

    def test_owner_layout_wins(self):
        token=self.request()
        new={'desk1':[0,2,1]}
        self.o.set('floorPlan',new)
        self.confirm(token)
        self.assertEqual(self.o.get('floorPlan'),new)
        self.assertFalse(self.o.get('decorDay'))

    def test_no_space_leaves_no_orphan(self):
        self.confirm(self.request(),None)
        self.assertFalse(self.o.get('objects'))
        self.assertFalse(self.o.get('floorPlan'))
        self.assertIsNone(self.request())

    def test_rollback_on_write_failure(self):
        token=self.request()
        original=self.o.set
        def broken(k,v):
            if k=='floorPlan':raise OSError('full')
            original(k,v)
        with patch.object(self.o,'set',side_effect=broken),self.assertRaises(OSError):
            self.confirm(token)
        self.assertFalse(self.o.get('objects'))
        self.assertFalse(self.o.get('decorDay'))

    def test_manual_activity_has_priority(self):
        self.o.maker.active='manual'
        self.assertIsNone(self.request())
        self.o.maker.active=None
        self.o.available=[]
        self.assertIsNone(self.request())
        self.proposal.assert_not_called()

    def test_retry_invalid_geometry_only(self):
        self.draw.side_effect=[ValueError(),[{},{}]]
        self.assertTrue(self.request())
        self.assertEqual(self.draw.call_count,2)

    def test_existing_items_and_override(self):
        self.assertEqual(habitat.action({'name':'โคมเห็ด'}),'light')
        self.assertEqual(habitat.action({'name':'Oak stool'}),'sit')
        self.o.set('objects',{'art1':dict(name='ดาว')})
        for use in ['water','not-an-action']:
            self.o.dispatch(dict(op='objectUse',id='art1',use=use))
        self.assertEqual(self.o.get('objects')['art1']['use'],'water')

class Plan(unittest.TestCase):
    def test_queue_and_novelty(self):
        result=dict(message=dict(content=json.dumps(IDEA)))
        with patch.object(work,'models',return_value=['local']),patch.object(work,'check_queue') as guard,patch.object(work,'api',return_value=result) as api:
            guard.side_effect=work.Blocked('hold')
            with self.assertRaises(work.Blocked):habitat.propose('local',{},['read'])
            api.assert_not_called()
            guard.side_effect=None
            with self.assertRaises(ValueError):habitat.propose('local',{},['read'])
            self.assertEqual(habitat.propose('local',{},['drink']),IDEA)
