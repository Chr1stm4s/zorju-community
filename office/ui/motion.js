// Each channel has its own clock. Compile once, then binary-search its keys during playback.
import * as T from './three.module.js';
import {updateSurfaces,grip,constrain} from './contact.js';
const V=T.Vector3,rad=Math.PI/180,clamp=T.MathUtils.clamp;
const down=new V(0,-1,0);
const smooth=x=>{x=clamp(x,0,1);return x*x*(3-2*x)};
const mix=(a,b,s)=>a+(b-a)*s;
const neutral={left:[-1,0,-6,-17],right:[-1,0,-6,-17],look:[0,0],body:[0,0,0]};
const rest=[0,0,0,0,0,0,0,0,36];
const cache=new WeakMap();
function channel(keys,initial,span){
 let total=0;
 const times=keys.map(k=>total+=span(k));
 return {times,keys,total,initial}
}
export function compile(clip){
 if(cache.has(clip))return cache.get(clip);
 let frames=clip.frames,tracks=clip.tracks;
 if(!tracks){
  // Earlier libraries used one rotating piece with offsets from a shared anchor.
  const hand=([x,y,z])=>[clip.part,x,y,-z];
  tracks=[{part:clip.part,keys:frames.map(f=>[f.ms,...['x','y','z'].map(a=>a===clip.axis?f.spin:0),0,f.lift,0,f.glow,f.hue??36])}];
  frames=frames.map(f=>({...f,left:hand(f.left),right:hand(f.right)}))
 }
 const actor=channel(frames,neutral,k=>k.ms);
 const joints=tracks.map(t=>{
  // Some models express the same beat times as absolute timestamps. Only convert
  // when they match the complete actor clock, to preserve independent rhythms.
  const same=t.keys.length===actor.times.length&&t.keys.every((k,i)=>k[0]===actor.times[i]);
  const keys=same?t.keys.map((k,i)=>[frames[i].ms,...k.slice(1)]):t.keys;
  const compliant=keys.every(k=>k.slice(1,7).every(v=>v===0));
  return {part:t.part,compliant,...channel(keys,rest,k=>k[0])}
 });
 const length=Math.max(actor.total,...joints.map(j=>j.total));
 const timeline={actor,joints,length,total:length*clip.cycles};
 cache.set(clip,timeline);return timeline
}
export const duration=clip=>compile(clip).total/1000+1.2;
// Stream every 60 Hz tick and every key boundary (including repeated cycles).
// A short press can start and finish between two ticks.
export function* trialTimes(clip){
 const {actor,joints,length}=compile(clip);
 const beats=[...new Set([0,...actor.times,...joints.flatMap(j=>j.times)])].sort((a,b)=>a-b);
 let frame=0,last=-1;
 function* through(t){
  while(frame/60<t){
   const next=frame++/60;
   if(next>last){last=next;yield next}
  }
  if(t>last){last=t;yield t}
 }
 for(let cycle=0;cycle<clip.cycles;cycle++){
  for(const beat of beats){
   const t=.5+(cycle*length+beat)/1000;
   if(beat)yield* through(t-.000001);
   yield* through(t)
  }
 }
 yield* through(duration(clip))
}
function interval(c,time,repeat,end){
 const {keys,times,initial}=c,last=keys.at(-1);
 if(end)return {a:last,b:initial,s:smooth(time/700),index:keys.length};
 if(time>=c.total)return {a:last,b:last,s:1,index:keys.length-1};
 let lo=0,hi=keys.length-1;
 while(lo<hi){const mid=(lo+hi)>>1;if(time<times[mid])hi=mid;else lo=mid+1}
 const start=lo?times[lo-1]:0;
 return {a:lo?keys[lo-1]:repeat?last:initial,b:keys[lo],s:smooth((time-start)/(times[lo]-start)),index:lo}
}
const blend=(a,b,s)=>a.map((v,i)=>mix(v,b[i],s));
export function sample(clip,time){
 const score=compile(clip),ms=Math.max(0,(time-.5)*1000);
 const end=ms>=score.total,repeat=ms>=score.length,t=end?ms-score.total:ms%score.length;
 const {a,b,s,index}=interval(score.actor,t,repeat,end);
 const joints=score.joints.map(track=>{
  const key=interval(track,t,repeat,end);
  const values=blend(key.a,key.b,key.s);
  if(track.compliant){
   // Passive controls yield a little under a palm. Explicit transforms always win.
   const pressure=frame=>Math.max(...[frame.left,frame.right].map(([id,,,gap])=>
    id===track.part?clamp(1-gap/14,0,1):0));
   values[5]-=mix(pressure(a),pressure(b),s)*1.6
  }
  return {part:track.part,values}
 });
 return {a,b,s,index,joints,body:blend(a.body,b.body,s),look:blend(a.look,b.look,s)}
}
export function resetJoint(item){
 for(const joint of item?.joints?.values()||[]){
  joint.rotation.set(0,0,0);joint.position.copy(joint.userData.origin);
  joint.material.emissiveIntensity=0
 }
 if(item?.lift)extend(item.lift)
}
function extend({rod,driver}){
 const gap=driver.position.y-driver.userData.origin.y;
 rod.visible=gap>1e-6;
 rod.scale.y=Math.max(.0000001,gap)
}
function moveParts(item,pose){
 for(const {part,values} of pose.joints){
  const joint=item.joints.get(part);if(!joint)continue;
  const [,rx,ry,rz,x,y,z,power,hue]=values;
  joint.rotation.set(rx*rad,ry*rad,rz*rad);
  joint.position.copy(joint.userData.origin).add(new V(x,y,z).multiplyScalar(.01));
  joint.material.emissive.setHSL(hue/360,.9,.52);joint.material.emissiveIntensity=power*.009
 }
 if(item.lift)extend(item.lift)
}
// Two links per arm. Solve the elbow triangle in body space with an outward bend pole.
function reach(arm,point,side,w){
 const elbow=arm.userData.elbow;
 const dir=point.clone().sub(arm.position),length=clamp(dir.length(),.16,.549);
 dir.normalize();
 const pole=new V(side*.55,-1,-.45);
 pole.addScaledVector(dir,-pole.dot(dir)).normalize();
 const along=(.29**2-.26**2+length**2)/(2*length);
 const upper=dir.clone().multiplyScalar(along).addScaledVector(pole,Math.sqrt(Math.max(0,.29**2-along**2)));
 const lower=dir.multiplyScalar(length).sub(upper).normalize();
 const q=new T.Quaternion().setFromUnitVectors(down,upper.normalize());
 arm.quaternion.slerp(q,w);
 lower.applyQuaternion(q.invert());
 elbow.quaternion.identity().slerp(new T.Quaternion().setFromUnitVectors(down,lower),w)
}
export function relax(a){
 a.body.position.z=0;a.body.rotation.set(0,0,0);a.head.rotation.z=0;
 a.arms.forEach(arm=>{arm.rotation.set(0,0,0);arm.userData.elbow.quaternion.identity()});
 a.legs.forEach(leg=>{leg.rotation.set(0,0,0);leg.userData.knee.rotation.set(0,0,0)})
}
function targets(a,item,frame){
 const {left,right}=frame;
 const pair=[left,right].map((h,i)=>grip(item.surfaces,h,a.arms[i].position,i?1:-1));
 // If a free hand is on the reachable side, switch hands instead of stretching
 // across the user's object. Keep the authored choice when both are viable.
 if((left[0]<0)!==(right[0]<0)){
  const busy=left[0]<0?1:0,free=1-busy,goal=pair[busy];
  const far=goal.distanceTo(a.arms[busy].position);
  if(far>.55&&goal.distanceTo(a.arms[free].position)+.08<far){
   pair[free]=grip(item.surfaces,frame[busy?'right':'left'],a.arms[free].position,free?1:-1);
   pair[busy]=grip(item.surfaces,frame[free?'right':'left'],a.arms[busy].position,busy?1:-1)
  }
 }
 return pair
}
export function perform(a,item,clip,time){
 const pose=sample(clip,time),sit=clip.support==='seat';
 moveParts(item,pose);
 // Help short controls by crouching while the hand approaches, then ease out.
 const crouch=frame=>Math.max(...[frame.left,frame.right].map(([id])=>{
  const part=item.surfaces[id];if(!part)return 0;
  const top=part.box.max.y+(part.node===item?0:part.node.position.y);
  return smooth((1.06-top)/.34)
 }));
 const assist=sit?0:mix(crouch(pose.a),crouch(pose.b),pose.s);
 const knee=sit?0:clamp(Math.max(pose.body[2],assist*75),0,75)*rad;
 const lean=clamp(pose.body[0]+assist*18+(clip.review?.lean||0)*mix(pose.a===neutral?0:1,pose.b===neutral?0:1,pose.s),-16,item.userData.size.y>1.4?13:28)*rad;
 // The seat front is at +.50, while a horizontal thigh reaches only .408.
 // Move the hips forward enough for the shins and shoes to clear the edge.
 a.body.position.z=sit?.245:0;
 a.body.position.y=(sit?.861:.902)-.75*(1-Math.cos(knee/2));
 a.body.rotation.set(lean,clamp(pose.body[1],-36,36)*rad,0);
 a.head.rotation.set(clamp(pose.look[0],-26,40)*rad-lean*.55,clamp(pose.look[1],-52,52)*rad,0);
 // Counter-rotate the legs so torso turns don't drag the feet along the floor.
 const inverse=a.body.quaternion.clone().invert();
 for(const leg of a.legs){
  leg.rotation.set(sit?-Math.PI/2:-knee/2,0,0);
  leg.quaternion.premultiply(inverse);
  leg.userData.knee.rotation.x=sit?Math.PI/2:knee
 }
 updateSurfaces(item,a.body);
 const from=targets(a,item,pose.a),to=targets(a,item,pose.b);
 let other=null;
 for(let j=0;j<2;j++){
  const arm=a.arms[j],side=j?1:-1;
  const target=from[j].lerp(to[j],pose.s);
  // Do not blend joint rotations after solving: the palm must remain outside the surface.
  const safe=constrain(item.surfaces,arm.position,target,other);
  reach(arm,safe,side,1);
  other=safe
 }
 return pose.index
}
