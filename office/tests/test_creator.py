import sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine

class Creator(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.events=[]
        self.o=engine.Office(Path(tmp.name),lambda kind,**data:self.events.append(kind))
        self.addCleanup(self.o.db.close)
        self.o.available=['small','medium']
        self.data=dict(op='recruit',initial=True,name='ใบชา',office='บ้านริมคลอง',avatar=0,look=2,
                       model='small',compute='local',skill='ออกแบบภาพ')

    def test_zero(self):
        self.o.say('มิน สร้างงานใหม่')
        self.assertFalse(self.o.profile() or self.o.people() or self.o.jobs())
        for field,value in [('office',' '),('name',''),('name','ทุกคน'),('model','other'),('compute','subscription'),('compute','hybrid'),('look',42),('avatar',-1)]:
            self.o.dispatch(dict(self.data,**{field:value}))
            self.assertEqual(self.events[-1],'recruitError')
            self.assertFalse(self.o.people() or self.o.profile())

    def test_one_employee_per_submission(self):
        self.o.dispatch(self.data)
        self.o.dispatch(self.data)
        self.assertEqual(len(self.o.people()),1)
        self.o.dispatch(dict(self.data,name='เมฆ',office='other',initial=False,model='medium'))
        self.assertEqual(self.o.profile()['office'],'บ้านริมคลอง')
        self.assertEqual([p['model'] for p in self.o.people()],['small','medium'])
        self.assertEqual(self.o.people()[0]['avatar'],'0')
        self.o.configure(dict(owner='คุณ',office='สวนชา',model='medium',brains={'1':'medium','2':''}))
        self.assertEqual([p['model'] for p in self.o.people()],['medium',''])
        self.assertEqual(self.o.profile()['office'],'สวนชา')
        old=self.o.profile()
        self.o.configure(dict(owner='test',compute='subscription'))
        self.assertEqual(self.o.profile(),old)

    def test_offline_setup(self):
        self.o.available=[]
        self.o.dispatch(dict(self.data,model=''))
        self.assertEqual(self.o.profile()['compute'],'local')
        self.assertEqual(self.o.profile()['model'],'')
        self.assertFalse(self.o.profile()['mic'])

    def test_rollback(self):
        with patch.object(self.o,'set',side_effect=[None,RuntimeError()]),self.assertRaises(RuntimeError):
            self.o.dispatch(self.data)
        self.assertFalse(self.o.profile() or self.o.people())
