import * as T from './three.module.js';
import {nearest,palm} from './contact.js';
import {perform,relax,resetJoint} from './motion.js';

const V=T.Vector3;
// Probe extremal vertices on moving parts. Existing joints may be embedded
// by design, so compare against the unanimated depth instead of forbidding it.
function probes(item){
 const result=[];
 for(const [id,node] of item.joints){
  const surface=item.surfaces[id],points=new Set();
  for(const k of ['X','Y','Z'])for(const sign of [1,-1]){
   const v=surface.vertices,coord='get'+k;
   let index=0;
   for(let i=1;i<v.count;i++)if(sign*v[coord](i)>sign*v[coord](index))index=i;
   points.add(index)
  }
  for(const index of points)result.push({id,node,point:new V().fromBufferAttribute(surface.vertices,index),base:new Map()})
 }
 return result
}

// Same checks in the offline rehearsal, the turntable and the live office.
// Work in body space so camera zoom, stage scale and room position don't affect depth.
export function inspector(item,clip){
 const surfaces=item.surfaces,sit=clip.support==='seat',moving=probes(item);
 return function inspect(rig,t){
  rig.node.updateWorldMatrix(true,true);
  let peak=0,collision='',at=0,part=-1;
  // Project every moving vertex onto the floor normal, even when tilted.
  for(const [id,node] of item.joints){
   const m=node.matrix.elements,v=surfaces[id].vertices;
   let low=Infinity;
   for(let i=0;i<v.count;i++)
    low=Math.min(low,m[1]*v.getX(i)+m[5]*v.getY(i)+m[9]*v.getZ(i)+m[13]);
   if(-low-.001>peak){peak=-low-.001;part=id;collision='part '+id+' through floor';at=t}
  }
  // Detect new intersections with neighbouring pieces.
  for(const probe of moving){
   const {id,point,base}=probe;
   const bodyPoint=point.clone().applyMatrix4(surfaces[id].toBody);
   for(const [k,other] of surfaces.entries()){
    if(k===id)continue;
    const hit=nearest(other,bodyPoint,0);
    if(!hit||hit.distance>=0)continue;
    if(t===0)base.set(k,-hit.distance);
    const extra=-hit.distance-(base.get(k)||0)-.045;
    if(extra>peak){peak=extra;part=id;collision='part '+id+' into '+k;at=t}
   }
  }
  const inv=rig.body.matrixWorld.clone().invert();
  const point=(node,x=0,y=0,z=0)=>new V(x,y,z).applyMatrix4(node.matrixWorld).applyMatrix4(inv);
  function test(name,center,radius,tolerance=.02){
   for(const [id,s] of surfaces.entries()){
    const hit=nearest(s,center,radius);
    if(!hit)continue;
    const depth=radius-hit.distance-tolerance;
    if(depth>peak){peak=depth;part=id;collision=name;at=t}
   }
  }
  test('head',point(rig.head,0,.04),.45);
  test('chest',new V(0,.32,0),.25);
  test('waist',new V(0,.125,0),.22);
  const hands=[];
  for(const [i,arm] of rig.arms.entries()){
   const side=i?'right':'left',elbow=arm.userData.elbow,knee=rig.legs[i].userData.knee;
   const hand=point(arm.userData.palm);hands.push(hand);
   test(side+' palm',hand,palm,.0005);
   test(side+' sleeve',point(arm,0,-.15),.127);
   test(side+' elbow',point(elbow),.09);
   test(side+' forearm',point(elbow,0,-.115,.022),.092);
   test(side+' wrist',point(elbow,0,-.2),.078);
   test(side+' knee',point(knee),.112);
   test(side+' shin',point(knee,0,-.16),.11);
   test(side+' shoe',point(knee,0,-.345,.127),.119);
   // Thigh contact with the cushion is intentional.
   if(!sit)test(side+' thigh',point(rig.legs[i],0,-.21),.122);
  }
  const overlap=2*palm-hands[0].distanceTo(hands[1]);
  if(overlap>peak){peak=overlap;part=-1;collision='hands';at=t}

  return {peak,collision,part,at,hands}
 }
}

const watches=new WeakMap();
export function guardedPose(rig,item,clip,time){
 let watch=watches.get(item);
 function draw(t){
  relax(rig);
  const index=perform(rig,item,clip,t);
  return {index,...watch.check(rig,t)}
 }
 if(!watch||watch.rig!==rig||watch.clip!==clip||watch.time>time){
  watch={check:inspector(item,clip),rig,clip,time:0,safe:null,frames:0};
  watches.set(item,watch);
  if(!draw(0).peak)watch.safe=0
 }
 const result=draw(time);
 watch.time=time;watch.frames++;
 const status=item.userData.guard={frames:watch.frames,collision:result.collision,held:!!result.peak};
 if(!result.peak){watch.safe=time;return result.index}
 // A display can run faster than the rehearsal or render at fractional times.
 // Never submit a bad pose. Recheck the last safe pose in the current transform.
 if(watch.safe!==null){
  const previous=draw(watch.safe);
  if(!previous.peak)return previous.index
 }
 resetJoint(item);relax(rig);
 status.blocked=true;
 return -1
}
