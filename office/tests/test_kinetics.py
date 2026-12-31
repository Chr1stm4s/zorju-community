"""Exercise local model contracts without network access."""
import json,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import kinetics,work,rehearsal

def plan():
    layer=dict(label='level',pattern='single',shape='cylinder',color='#339977',
               size=[45,22,45],rotation=0,rise=0,delay=0,travel=1300,hold=300)
    beat=dict(ms=700,left=55,right=65,lean=0,look=8,turn=0,drive=100,glow=55,hue=180)
    return dict(levels=[layer,dict(layer,rotation=90),dict(layer,rotation=-180,rise=14)],
                color='#aa5544',spacing=25,height=85,handle='sphere',
                description='spin and raise',action='spin',beats=[beat,beat])

def response(data):
    return dict(message={'content':json.dumps(data)})

class Kinetic(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(work,'check_queue'))
        self.enterContext(patch.object(work,'models',return_value=['local']))
        self.api=self.enterContext(patch.object(work,'api'))

    def test_counterrotation_and_separate_clocks(self):
        drive=dict(direction='clockwise',degrees=120,delayMs=100,travelMs=1800)
        tune=dict(action='dual',topLiftCm=18,oppositePair=[1,2],gripHeight=78,spacing=24,
                  drives=[drive,dict(drive,delayMs=300)])
        self.api.side_effect=[response(plan()),response(tune)]
        parts,clip=kinetics.create('local','turn','medium',lambda:True)
        groups=clip['mechanism']['groups']
        self.assertEqual([g['rotation'] for g in groups],[120,-120])
        self.assertEqual([g['lift'] for g in groups],[0,18])
        a,b=clip['tracks'][:2]
        self.assertEqual(b['keys'][0][0]-a['keys'][0][0],200)
        self.assertEqual(b['keys'][1][5],18)
        self.assertEqual(a['keys'][-1][2],0)
        self.assertEqual(parts[-2]['center'][1],78)
        self.assertEqual(parts[-3]['center'][1],78)

    def test_cancel_before_tuning(self):
        self.api.return_value=response(plan())
        with self.assertRaises(work.Blocked):
            kinetics.create('local','turn','medium',iter([True,False]).__next__)
        self.api.assert_called_once()

    def test_no_downgrade_or_untrusted_shapes(self):
        sample=plan()
        sample['levels'][2]['rotation']=sample['levels'][2]['rise']=0
        with self.assertRaises(work.Blocked):kinetics.build(sample,'medium')
        sample=plan()
        sample['levels'][1]['shape']='script'
        with self.assertRaises(ValueError):kinetics.build(sample,'medium')
        with self.assertRaises(ValueError):rehearsal.inspect_result(dict(subframes=-1))

    def test_refit_retains_all_drives_and_does_not_mutate_old_controls(self):
        parts,clip=kinetics.build(plan(),'medium')
        item=dict(parts=parts,motion=clip,size='medium')
        self.api.return_value=response(dict(height=78,spacing=24))
        changed,new=kinetics.rebuild('local',item,'press',[dict(collision='left forearm')],lambda:True)
        self.assertIs(new,clip)
        self.assertEqual(parts[-1]['center'][1],85)
        self.assertEqual(changed[-1]['center'][1],78)
