// Each motion starts and ends clear within ONE 60 Hz tick. A midpoint-only
// check misses the sliding pin, and the rotating bar ends where it began.
import assert from 'node:assert/strict';
import * as T from '../ui/three.module.js';
import {furnishing} from '../ui/solids.js';
import {perform,relax} from '../ui/motion.js';
import {inspector,guardedPose} from '../ui/guard.js';

function node(parent,x,y,z=0){
 const child=new T.Group();parent?.add(child);child.position.set(x,y,z);return child
}
const root=node(null,0,0,2),body=node(root,0,.902);
const rig={node:root,body,head:node(body,0,.93),arms:[],legs:[]};
for(const s of [-1,1]){
 const arm=node(body,s*.317,.497),elbow=node(arm,0,-.29);
 arm.userData.elbow=elbow;arm.userData.palm=node(elbow,0,-.26);
 const leg=node(body,s*.157,-.025);
 leg.userData.knee=node(leg,0,-.408);
 rig.arms.push(arm);rig.legs.push(leg)
}
function part(center,size,shape='box'){return {shape,size,center,tilt:0,color:'#188099'}}
function drive(part,x,y,z,angle=0){
 return {part,pivot:[0,0,0],keys:[[10,0,0,angle,x,y,z,0,0]]}
}
function scenario(pieces,tracks){
 const clip={support:'floor',cycles:1,tracks,frames:[{ms:10,
  left:[-1,0,0,0],right:[-1,0,0,0],body:[0,0,0],look:[0,0]}]};
 const item=furnishing({use:'motion',size:'medium',motion:clip,
  parts:[...pieces,part([0,1,0],[156,2,80])]});
 const check=inspector(item,clip);
 function draw(t,fn=check){
  relax(rig);perform(rig,item,clip,t);
  return fn(rig,t)
 }
 assert.equal(draw(.5).peak,0);
 assert.equal(draw(.51,inspector(item,clip)).peak,0);
 const r=draw(.51);
 assert.ok(r.extra<1000);
 return {item,clip,r,draw}
}
const fine=part([-30,40,0],[.02,9,4]),wall=part([-16.87,40,0],[.02,18,8]);
const {item,clip,r,draw}=scenario([fine,wall],[drive(0,60,0,0)]);
assert.equal(draw(.505,inspector(item,clip)).peak,0);
assert.ok(r.between&&r.at>.5&&r.at<.505&&r.collision==='part 0 into 1');
guardedPose(rig,item,clip,.5);
guardedPose(rig,item,clip,.51);
assert.ok(item.userData.guard.held);
assert.ok(item.joints.get(0).position.x<-.29);
guardedPose(rig,item,clip,.55);
assert.ok(item.userData.guard.held,'must not teleport across a known barrier');
const moving=scenario([fine,part([8,40,0],[.06,16,9])],
 [drive(0,60,0,0),drive(1,-37,0,0)]);
assert.ok(moving.r.between);
const turn=scenario([part([0,45,0],[63,.7,2]),part([13,64,0],[2,1,2])],[drive(0,0,0,0,360)]);
assert.ok(turn.r.between);
const ring=part([0,44,0],[43,43,14],'ring');
const pin=x=>part([x,44,-24],[1,1,2]);
assert.equal(scenario([pin(0),ring],[drive(0,0,0,48)]).r.peak,0,'torus hole');
assert.ok(scenario([pin(17.5),ring],[drive(0,0,0,48)]).r.between);
const tiny=new T.Mesh(new T.BoxGeometry(.001,.01,.02));body.add(tiny);
tiny.position.set(-.1687,.40-.902,-2);
const actor=scenario([fine],[drive(0,60,0,0)]);
assert.ok(actor.r.between&&actor.r.collision.includes('torso'));
tiny.removeFromParent();
console.log({pin:r.at,opposing:moving.r.at,rotation:turn.r.at,actor:actor.r.at});
