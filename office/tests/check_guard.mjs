// Node.js 22+. Include a collision shorter than one 60 Hz tick.
import assert from 'node:assert/strict';
import * as T from '../ui/three.module.js';
import {furnishing} from '../ui/solids.js';
import {duration,trialTimes} from '../ui/motion.js';
import {guardedPose} from '../ui/guard.js';

const pose={ms:18001,left:[-1,0,0,0],right:[-1,0,0,0],look:[0,0],body:[0,0,0]};
function key(ms,y){return [ms,0,0,0,0,y,0,0,0]}
const track={part:0,pivot:[0,0,0],keys:[key(1004,0),key(1,-25),key(1,0)]};
const clip={support:'floor',frames:[pose],cycles:4,tracks:[track]};
const times=[...trialTimes(clip)];
const ticks=new Set(times);
for(let i=0;i/60<duration(clip);i++)assert.ok(ticks.has(i/60),'missing frame '+i);
for(let i=0;i<clip.cycles;i++){
 const t=.5+(18001*i+1005)/1000;
 assert.ok(ticks.has(t),'missed short key in repetition '+i)
}
assert.equal(times.at(-1),duration(clip));
assert.ok(times.every((t,i)=>!i||t>times[i-1]));
assert.ok(times.length>4300);

const part=(y,h)=>({shape:'box',size:[30,h,24],center:[0,y,0],tilt:0,color:'#355644'});
const item=furnishing({size:'medium',parts:[part(5,10),part(45,70)],motion:clip,use:'motion'});
function node(parent,x,y,z=0){
 const child=new T.Group();parent?.add(child);child.position.set(x,y,z);return child
}
const root=node(null,0,0,1.2),body=node(root,0,.902);
root.rotation.y=Math.PI;
const rig={node:root,body,head:node(body,0,.93),arms:[],legs:[]};
for(const s of [-1,1]){
 const arm=node(body,s*.317,.497),elbow=node(arm,0,-.29);
 arm.userData.elbow=elbow;arm.userData.palm=node(elbow,0,-.26);
 const leg=node(body,s*.157,-.025);
 leg.userData.knee=node(leg,0,-.408);
 rig.arms.push(arm);rig.legs.push(leg)
}
let checked=0,held=0;
for(const t of [...Array.from({length:144*3},(_,i)=>i/144),1.505].sort((a,b)=>a-b)){
 guardedPose(rig,item,clip,t);
 assert.equal(item.userData.guard.frames,++checked);
 if(item.userData.guard.held)held++;
 const base=item.joints.get(0);
 assert.ok(base.position.y>=base.userData.origin.y-1e-8,'bad pose reached display');
 if(t===1.505)assert.match(item.userData.guard.collision,/floor/)
}
assert.ok(held>0&&held<checked);
console.log({rehearsalFrames:times.length,liveFrames:checked,unsafeFramesHeld:held})
