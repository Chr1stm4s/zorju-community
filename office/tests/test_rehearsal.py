"""Repair feedback, stale WebView responses and evidence gates."""
import base64,sys,unittest
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import rehearsal,work

def data(**kw):
    r=dict(bad=False,frames=55,tries=3,angle=0,offset=.08,lean=-6,grips=12,paired=6,
           miss=0,peak=0,worst=.002,collision='',at=1,jumps=0,which='right part 2',
           image=base64.b64encode(b'\xff\xd8\xff\xd9').decode())
    return dict(r,**kw)

def clip(ms=500,withdraw=0):
    return dict(action='จับวงแหวน',description='ยกวงแหวน',version=2,support='floor',tracks=[],
                frames=[dict(left=[1,0,0,withdraw],right=[2,0,0,withdraw],body=[3,0,0],ms=ms)])

class Review(unittest.TestCase):
    def setUp(self):
        self.o=Mock()
        self.s=rehearsal.Studio(self.o)
        self.rebuild=self.enterContext(patch.object(rehearsal.redesign,'rebuild',side_effect=work.Blocked('unavailable')))
        self.notify=Mock()
        self.decide=self.enterContext(patch.object(rehearsal,'decide',return_value=dict(action='rewrite',lean=0)))
        self.enterContext(patch('motion.grip_pair',return_value=[]))
        self.item=dict(motion=clip(),name='วงแหวน',parts=[dict(center=[0,i*25,0],size=[10,20,10]) for i in range(3)],size='medium')
        self.render=self.enterContext(patch.object(self.s,'render',return_value=data()))
        self.see=self.enterContext(patch.object(rehearsal,'see',return_value=''))
        self.rewrite=self.enterContext(patch.object(rehearsal.motion,'compose',return_value=clip(800)))

    def review(self,current=lambda:True):
        return self.s.review('local',self.item,None,'จับ',current,self.notify)

    def test_refit_moves_grips_and_matching_track_together(self):
        obj=clip()
        obj['tracks']=[dict(part=1,keys=[[20,0,0]])]
        obj['frames'][0]['right'][1]=13
        with patch('motion.grip_pair',return_value=[2,1]):
            result=rehearsal.refit(obj,self.item['parts'])
        self.assertEqual(result['frames'][0]['right'],[1,0,0,0])
        self.assertEqual(result['tracks'][0]['part'],2)
        self.assertEqual(obj['tracks'][0]['part'],1)
        self.assertEqual(obj['frames'][0]['right'][1],13)

    def test_retest_after_local_refit(self):
        self.decide.return_value=dict(action='refit',lean=0)
        self.render.side_effect=[data(miss=12),data()]
        with patch('motion.grip_pair',return_value=[2,1]):
            result=self.review()
        self.rewrite.assert_not_called()
        self.assertEqual(result['review']['attempts'],2)
        self.assertEqual(result['frames'][0]['right'][0],1)

    def test_retests_before_accepting_vision_and_geometry(self):
        self.render.side_effect=[data(miss=4,peak=.1,collision='head',jumps=1),data()]
        self.see.side_effect=['']
        self.enterContext(patch.object(rehearsal,'adjust',return_value=None))
        result=self.review()
        self.assertEqual(result['review']['attempts'],2)
        self.assertEqual(result['review']['tries'],6)
        self.assertTrue(result['review']['vision'])
        self.assertEqual(result['frames'][0]['ms'],800)
        reason=self.rewrite.call_args.kwargs['feedback']
        for detail in ['Missed','head','jumps']:self.assertIn(detail,reason)
        self.assertNotIn('review',self.item['motion'])
        self.assertNotIn('image',result['review'])

    def test_vision_adjusts_existing_motion_without_rewriting(self):
        self.decide.return_value=dict(action='adjust',lean=0)
        self.item['motion']['tracks']=[dict(part=1,keys=[[500,90,0,0,0,10,0,70,60]])]
        self.see.side_effect=[dict(issue='impossible_posture',fix='Lean back',tempo=120,amplitude=60,lean=-6),'']
        result=self.review()
        self.assertEqual(result['frames'][0]['body'],[-3,0,0])
        self.assertEqual(result['tracks'][0]['keys'][0],[600,54,0,0,0,6,0,70,60])
        self.assertEqual(self.item['motion']['tracks'][0]['keys'][0][1],90)
        self.rewrite.assert_not_called()

    def test_noop_vision_edit_still_corrected_and_retested(self):
        self.decide.return_value=dict(action='adjust',lean=0)
        self.see.side_effect=[dict(issue='missed_grip',fix='Reach further',tempo=100,amplitude=100,lean=0),'']
        result=self.review()
        self.assertEqual(result['frames'][0]['body'][0],8)
        self.assertEqual(self.render.call_count,2)
        self.rewrite.assert_not_called()

    def test_vision_alone_can_reject_a_pose(self):
        self.see.side_effect=['twisted posture','']
        result=self.review()
        self.assertEqual(result['review']['attempts'],2)

    def test_no_hover_instead_of_grasp(self):
        self.enterContext(patch.object(rehearsal,'adjust',return_value=None))
        self.render.side_effect=[data(miss=1),data(grips=0,paired=0),data(paired=0),data()]
        self.rewrite.side_effect=[clip(600,10),clip(700),clip(900)]
        self.assertEqual(self.review()['review']['attempts'],4)

    def test_no_loop_and_no_silent_success(self):
        self.enterContext(patch.object(rehearsal,'adjust',return_value=None))
        self.render.return_value=data(miss=2)
        with self.assertRaises(work.Blocked):self.review()
        self.assertEqual(self.render.call_count,2)

    def test_learner_can_continue_beyond_four_rounds_and_twelve_stances(self):
        self.render.side_effect=[data(miss=1,angle=i*.1,tries=1) for i in range(17)]+[data(tries=1)]
        self.decide.return_value=dict(action='stance',turn=6,distance=0,lean=0)
        result=self.review()
        self.assertEqual(result['review']['attempts'],18)
        self.assertEqual(result['review']['checked'],18*55)
        self.assertEqual(self.decide.call_count,17)

    def test_stop_when_model_has_no_new_approach(self):
        self.render.return_value=data(miss=1)
        self.decide.return_value=dict(action='stop')
        with self.assertRaises(work.Blocked):self.review()
        self.assertEqual(self.render.call_count,1)

    def test_no_progress_despite_novel_timing(self):
        self.render.return_value=data(jumps=1)
        self.decide.return_value=dict(action='adjust',lean=0)
        with self.assertRaises(work.Blocked):self.review()
        self.assertEqual(self.render.call_count,2)

    def test_unlimited_frame_count_and_invalid_shape_edits(self):
        self.assertEqual(rehearsal.inspect_result(data(frames=95000))['frames'],95000)
        bad=dict(action='reshape',part=1,scale=[50,40,40],move=[0,0,0],tilt=0,distance=0,lean=0,turn=0)
        for edit in [dict(part=4),dict(move=[float('nan'),0,0]),dict(action='script'),dict(scale=[20,0,60])]:
            with self.assertRaises(ValueError):
                rehearsal.motion.check(dict(bad,**edit),rehearsal.plan_schema(2))

    def test_geometry_retry_and_rollback(self):
        parts=[dict(center=[0,10,0],size=[30,20,20],color='#abcd00',shape='box',tilt=0),
               dict(center=[0,30,0],size=[30,20,20],color='#abcdee',shape='round',tilt=0)]
        self.item['parts']=parts
        self.item['motion']['frames'][0]['right'][0]=1
        edit=dict(action='reshape',part=1,scale=[100,50,100],move=[0,0,0],tilt=0,lean=0)
        self.decide.side_effect=[dict(action='adjust',lean=1),edit,dict(action='stop')]
        self.render.return_value=data(collision='wrist',peak=.04,part=1)
        with self.assertRaises(work.Blocked):self.review()
        self.assertIs(self.item['parts'],parts)
        self.decide.side_effect=[edit]
        self.render.side_effect=[data(collision='wrist',peak=.04,part=1),data()]
        result=self.review()
        self.assertEqual(result['review']['reshaped'],[1])
        self.assertEqual(self.render.call_args.args[0]['stance'],dict(angle=0,offset=.08,lean=-6))
        self.assertEqual(self.item['parts'][1]['size'],[30,10,20])
        self.assertEqual(self.item['parts'][1]['center'][1],25)
        self.assertEqual(parts[1]['center'][1],30)

    def test_invalidated_while_deciding(self):
        self.render.return_value=data(miss=2)
        self.decide.return_value=dict(action='rewrite',lean=0)
        with self.assertRaises(work.Blocked):self.review(iter([True,True,True,False]).__next__)
        self.rewrite.assert_not_called()

    def test_stalled_candidate_replaced_only_after_a_fresh_pass(self):
        before=self.item['parts']
        replacement=[dict(p,size=[12,20,10]) for p in before]
        self.rebuild.side_effect=None
        self.rebuild.return_value=(replacement,clip(900))
        self.decide.return_value=dict(action='redesign')
        self.render.side_effect=[data(collision='shoe',peak=.03),data(meshes=48)]
        result=self.review()
        self.assertEqual(result['review']['redesigns'],1)
        self.assertEqual(result['review']['checked'],110)
        self.assertEqual(result['review']['meshes'],48)
        self.assertEqual(self.render.call_args.args[0]['parts'],replacement)
        self.assertEqual(self.item['parts'],replacement)
        self.assertEqual(before[0]['size'],[10,20,10])
        self.see.assert_called_once()

    def test_no_silent_downgrade_to_one_hand(self):
        before=self.item['parts']
        replacement=[dict(p,size=[12,20,10]) for p in before]
        self.rebuild.side_effect=None
        one=clip(700)
        one['frames'][0]['right'][0]=-1
        self.rebuild.return_value=(replacement,one)
        self.decide.return_value=dict(action='stop')
        self.render.return_value=data(paired=0)
        with self.assertRaises(work.Blocked):self.review()
        self.rebuild.assert_called_once()
        self.assertIs(self.item['parts'],before)
        self.see.assert_not_called()

    def test_cancel_rebuild_preserves_original(self):
        before=self.item['parts']
        self.decide.return_value=dict(action='redesign')
        running=True
        def cancel(*args):
            nonlocal running
            running=False
            return [],clip()
        self.rebuild.side_effect=cancel
        self.render.return_value=data(miss=1)
        with self.assertRaises(work.Blocked):self.review(lambda:running)
        self.assertIs(self.item['parts'],before)
        self.assertEqual(self.render.call_count,1)

    def test_missing_effect_fails_even_when_grips_pass(self):
        self.render.return_value=data(mechanismMissing=True)
        with self.assertRaises(work.Blocked):self.review()
        self.rebuild.assert_called_once()
        self.see.assert_not_called()

    def test_articulated_redesign_tracks_share_an_axis(self):
        base=dict(pattern='single',shape='box',size=[70,65,55],label='base',color='#975529')
        top=dict(base,pattern='gable',size=[70,23,55],label='lid')
        beat=dict(left=55,right=45,lean=0,look=12,turn=3,ms=850,glow=22,hue=40)
        plan=dict(height=84,spacing=22,handle='round',color='#115533',movingFrom=2,
                  levels=[base,top],action='open',description='turn and lift',
                  rotationDegrees=120,riseCentimeters=19,beats=[dict(beat,drive=i) for i in (0,100,0)])
        parts,fresh=rehearsal.redesign.assemble(plan,'medium',True)
        self.assertEqual(fresh['mechanism']['parts'],[1,2])
        for t in fresh['tracks'][:2]:
            self.assertEqual(t['axisCenter'],[0,28])
            self.assertEqual(t['keys'][1][2],120)
            self.assertEqual(t['keys'][1][5],19)
        self.assertEqual(fresh['frames'][0]['right'][0],len(parts)-1)
        edited=list(parts)
        edited[-1]=dict(parts[-1],center=[22,72,-51])
        mounted=rehearsal.redesign.align_mount(edited,fresh)
        self.assertEqual(mounted[-3]['center'][1],78)
        self.assertEqual(mounted[-4]['size'][1],73)
        self.assertEqual(parts[-3]['center'][1],84)

    def test_cancel_during_render(self):
        with self.assertRaises(work.Blocked):self.review(iter([True,False]).__next__)
        self.see.assert_not_called()

    def test_geometry_only_is_labelled(self):
        self.see.return_value=None
        self.assertFalse(self.review()['review']['vision'])

    def test_reject_malformed_results(self):
        for bad in [data(peak=float('nan')),data(tries=0),data(lean=70),data(grips=True),data(image='hello')]:
            with self.assertRaises(ValueError):rehearsal.inspect_result(bad)

    def test_token_used_once_and_cancel_while_waiting(self):
        studio=rehearsal.Studio(self.o)
        def reply(event,token,**kw):
            studio.receive(dict(token='stale',result=data(miss=1)))
            studio.receive(dict(token=token,result=data()))
            studio.receive(dict(token=token,result=data(miss=4)))
        self.o.emit.side_effect=reply
        self.assertEqual(studio.render(self.item,{},lambda:True)['miss'],0)
        self.o.emit.side_effect=None
        with self.assertRaises(work.Blocked):studio.render(self.item,{},lambda:False)
        self.assertFalse(studio.waiting)

class Library(unittest.TestCase):
    def setUp(self):
        import tempfile,engine
        root=self.enterContext(tempfile.TemporaryDirectory())
        self.o=engine.Office(Path(root),Mock())
        self.addCleanup(self.o.db.close)
        self.o.available=['local']
        self.o.state=Mock()
        self.enterContext(patch('maker.threading.Thread',side_effect=lambda target,daemon:Mock(start=target)))
        self.review=self.enterContext(patch.object(self.o.studio,'review'))
        self.old=dict(clip(),id='previous',review={'size':'medium'})
        self.o.maker.draft=dict(motion=self.old,id='art1',parts=[{},{}],actor=None,model='local',brief='จับ')

    def test_resize_checked_before_save(self):
        msg=dict(op='storeObject',id='art1',size='large',name='wheel')
        self.review.side_effect=work.Blocked('no grip')
        self.o.dispatch(msg)
        self.assertFalse(self.o.get('objects'))
        self.assertEqual(self.o.maker.draft['motion'],self.old)
        self.review.side_effect=None
        self.review.return_value=dict(clip(),id='new',review={'size':'large'})
        self.o.dispatch(msg)
        item=self.o.get('objects')['art1']
        self.assertEqual(item['motion']['review']['size'],item['size'])
        self.assertEqual(item['motion']['id'],'new')
        self.assertIsNone(self.o.maker.draft)

    def test_failed_retest_keeps_original(self):
        self.o.dispatch(dict(op='storeObject',id='art1',size='medium',name='wheel'))
        self.review.side_effect=work.Blocked('no grip')
        self.o.dispatch(dict(op='animateObject',id='art1',model='local',retest=True))
        self.review.assert_called_once()
        self.assertEqual(self.o.get('objects')['art1']['motion'],self.old)

class Vision(unittest.TestCase):
    @patch.object(work,'models',return_value=['local'])
    @patch.object(work,'check_queue')
    @patch.object(work,'api')
    def test_send_only_rehearsal_to_local_vision(self,api,queue,models):
        api.side_effect=[{'capabilities':['completion']},{'capabilities':['vision']},
                         {'message':{'content':'{"issue":"ok","fix":""}'}}]
        self.assertIsNone(rehearsal.see('local',clip(),data()))
        self.assertEqual(rehearsal.see('local',clip(),data()),'')
        url,payload=api.call_args.args
        self.assertEqual(url,work.OLLAMA+'/api/chat')
        self.assertEqual(payload['messages'][1]['images'],[data()['image']])
        with self.assertRaises(work.Blocked):rehearsal.see('missing',clip(),data())
