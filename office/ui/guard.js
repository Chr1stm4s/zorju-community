import * as T from './three.module.js';
import {actorCheck} from './mesh-contact.js';
import {mechanismCheck} from './sweep.js';
import {perform,relax,resetJoint,trialTimes} from './motion.js';

const V=T.Vector3;
// The same solver and surfaces are used for rehearsal and live playback.
export function inspector(item,clip){
 const surfaces=item.surfaces,actor=actorCheck(),mechanism=mechanismCheck(item,clip);
 let last=null;
 function measure(rig,t){
  rig.node.updateWorldMatrix(true,true);
  const frame=mechanism.capture(rig);
  let peak=0,collision='',at=0,part=-1;
  for(const [id,node] of item.joints){
   const m=node.matrix.elements,v=surfaces[id].vertices;
   let low=Infinity;
   for(let i=0;i<v.count;i++)
    low=Math.min(low,m[1]*v.getX(i)+m[5]*v.getY(i)+m[9]*v.getZ(i)+m[13]);
   if(-low-.001>peak){peak=-low-.001;part=id;collision='part '+id+' through floor';at=t}
  }
  const clash=mechanism.hit(frame,t);
  if(!peak&&clash)({peak,collision,part,at}=clash);
  const inv=rig.body.matrixWorld.clone().invert();
  const body=actor(rig,surfaces);
  if(body.peak>peak){peak=body.peak;collision=body.collision;part=body.part;at=t}
  const hands=rig.arms.map(arm=>new V().setFromMatrixPosition(arm.userData.palm.matrixWorld).applyMatrix4(inv));
  return {peak,collision,part,at,hands,meshes:body.count,frame,t}
 }
 return function inspect(rig,t){
  const end=measure(rig,t);
  let extra=0;
  function between(a,b){
   const risk=mechanism.split(a.frame,b.frame);
   if(!risk)return null;
   // Evaluate the real easing curves and solve the elbows again. Interpolating
   // the two rendered arm poses would miss curved paths and full revolutions.
   const mid=(a.t+b.t)*.5;
   if(mid===a.t||mid===b.t||b.t-a.t<=1e-10||extra>=4096){
    if(risk===true)return {part:-1,collision:'unresolved avatar clearance',at:mid,peak:1e-6};
    return {...risk,at:mid,peak:1e-6}
   }
   relax(rig);perform(rig,item,clip,mid);
   const probe=measure(rig,mid);extra++;
   if(probe.peak)return probe;
   return between(a,probe)||between(probe,b)
  }
  const hit=last&&!last.peak&&!end.peak&&last.t<t?between(last,end):null;
  last=end;
  if(extra){relax(rig);perform(rig,item,clip,t);rig.node.updateWorldMatrix(true,true)}
  const result=hit||end;
  return {peak:result.peak,collision:result.collision,at:result.at,part:result.part,
          hands:end.hands,meshes:end.meshes,extra,between:!!hit}
 }
}

const watches=new WeakMap();
export function rollbackGuard(item){watches.delete(item)}
export function guardedPose(rig,item,clip,time,onStep){
 let watch=watches.get(item);
 function draw(t){
  relax(rig);
  const index=perform(rig,item,clip,t);
  return {index,...watch.check(rig,t)}
 }
 if(!watch||watch.rig!==rig||watch.clip!==clip||watch.time>time){
  const timeline=trialTimes(clip);
  watch={check:inspector(item,clip),rig,clip,time:0,safe:null,frames:0,timeline,next:timeline.next(),fault:null};
  watches.set(item,watch);
 }
 // Low refresh rates must not skip a key or a complete round trip. Latch
 // a fault until the interaction restarts instead of jumping over a barrier.
 let result=watch.fault,extra=0;
 while(!result&&!watch.next.done&&watch.next.value<time){
  const t=watch.next.value;
  watch.next=watch.timeline.next();
  if(t<=watch.time&&watch.safe!==null)continue;
  const r=draw(t);extra+=1+r.extra;
  if(r.peak)result=r;
  else{watch.safe=t;onStep?.()}
 }
 if(!result)result=draw(time);
 watch.time=time;watch.frames++;
 const status=item.userData.guard={frames:watch.frames,collision:result.collision,held:!!result.peak,
   extra:extra+result.extra,at:result.at};
 if(!result.peak){watch.safe=time;return result.index}
 watch.fault=result;
 if(watch.safe!==null){
  const previous=draw(watch.safe);
  if(!previous.peak)return previous.index
 }
 resetJoint(item);relax(rig);
 status.blocked=true;
 return -1
}
