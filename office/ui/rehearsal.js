// Test the same rig, mesh transforms and solver used by the office, off camera.
import * as T from './three.module.js';
import {person} from './room.js';
import {seated,furnishing} from './solids.js';
import {accessAngles,standOff,motionRadius} from './layout.js';
import {nearest,palm} from './contact.js';
import {perform,relax,sample,trialTimes,resetJoint} from './motion.js';

const V=T.Vector3;
const pause=()=>new Promise(resolve=>setTimeout(resolve,0));
let renderer;
function photo(scene,pose,times,angle,center,width){
 // Only the synthetic rehearsal scene is drawn. Never capture the desktop.
 const side=288,canvas=document.createElement('canvas'),ctx=canvas.getContext('2d');
 canvas.width=side*3;canvas.height=side*2;
 if(!renderer){
  renderer=new T.WebGLRenderer({antialias:true,powerPreference:'low-power'});
  renderer.setSize(side,side,false)
 }
 const view=new T.OrthographicCamera(-width,width,width,-width,.1,30);
 for(let row=0;row<2;row++){
  const a=angle+(row?3.34:1.52);
  view.position.copy(center).add(new V(6*Math.sin(a),row?4.2:1.6,6*Math.cos(a)));
  view.lookAt(center);
  times.forEach((t,i)=>{
   pose(t);
   renderer.render(scene,view);
   ctx.drawImage(renderer.domElement,i*side,row*side)
  })
 }
 return canvas.toDataURL('image/jpeg',.84).split(',')[1]
}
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
function examine(rig,item,clip,times,pose,probes){
 let paired=0,peak=0,collision='',at=0,miss=0,grips=0,worst=0,which='',jumps=0,prev;
 const shots=[],active=[];
 const surfaces=item.surfaces;
 const sit=clip.support==='seat';
 for(const t of times){
  pose(t);
  // Test for new deep intersections with neighbouring pieces and the floor.
  for(const probe of probes){
   const {id,node,point,base}=probe;
   const bodyPoint=point.clone().applyMatrix4(surfaces[id].toBody);
   const buried=-point.clone().applyMatrix4(node.matrixWorld).y-.018;
   if(buried>peak){peak=buried;collision='part '+id+' through floor';at=t}
   for(const [k,other] of surfaces.entries()){
    if(k===id)continue;
    const hit=nearest(other,bodyPoint,0);
    if(!hit||hit.distance>=0)continue;
    if(t===0)base.set(k,-hit.distance);
    const extra=-hit.distance-(base.get(k)||0)-.045;
    if(extra>peak){peak=extra;collision='part '+id+' into '+k;at=t}
   }
  }
  const inv=rig.body.matrixWorld.clone().invert();
  const point=(node,x=0,y=0,z=0)=>new V(x,y,z).applyMatrix4(node.matrixWorld).applyMatrix4(inv);
  function test(name,center,radius,tolerance=.02){
   for(const s of surfaces){
    const hit=nearest(s,center,radius);
    if(!hit)continue;
    const depth=radius-hit.distance-tolerance;
    if(depth>peak){peak=depth;collision=name;at=t}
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
  if(overlap>peak){peak=overlap;collision='hands';at=t}
  const sceneHands=hands.map(p=>p.clone().applyMatrix4(rig.body.matrixWorld));
  if(prev&&t-prev.t<=.061&&sceneHands.some((h,i)=>h.distanceTo(prev.hands[i])>.33))jumps++;
  prev={hands:sceneHands,t};
  const {a,b,s}=sample(clip,t);
  // Measure held contacts, including the end of every short tap. A free hand
  // or an intentional withdrawal must not count as a missed grasp.
  let touched=0;
  for(const [i,key] of ['left','right'].entries()){
   const target=s===0?a:b;
   const [id,,,gap]=target[key];
   const held=a[key][0]===id&&a[key][3]<=0;
   if(id<0||gap>0||(!held&&s<.99))continue;
   const both=target.left[0]>=0&&target.right[0]>=0;
   const clearance=Math.min(...(both?[hands[i]]:hands).map(h=>nearest(surfaces[id],h).distance-palm));
   if(!Number.isFinite(clearance))throw Error('geometry');
   grips++;touched++;
   if(clearance>.026)miss++;
   if(clearance>worst){worst=clearance;which=key+' part '+id+' at '+t.toFixed(2)+'s'}
  }
  if(touched===2)paired++;
  if(touched)shots.push(t);
  if(t>.5&&s>.1&&b!==a)active.push(t)
 }
 const poses=active.length?active:times;
 // Show the working arc. Avoid using the same neutral stance for the first
 // and last panel when a single object is held throughout the gesture.
 const contactSpan=shots.length>=3&&shots.at(-1)-shots[0]>.3;
 const sequence=contactSpan?shots:poses;
 const middle=shots.length?shots[Math.floor(shots.length/2)]:poses[Math.floor(poses.length/2)];
 const claim=clip.frames.some(f=>[f.left,f.right].some(h=>h[0]>=0&&h[3]<=0));
 if(claim&&!grips){miss=1;which='missing contact samples'}
 const bad=peak>0||miss>0||jumps>0;
 const score=peak*12+miss/Math.max(1,grips)+worst*2+jumps*.15;
 return {bad,score,paired,frames:times.length,miss,grips,jumps,which,peak,collision,at,worst,
  shots:[sequence[Math.floor(sequence.length*.12)],middle,sequence[Math.floor(sequence.length*.88)]].sort((x,y)=>x-y)}
}
export async function rehearse(spec,actor){
 const scene=new T.Scene(),item=furnishing(spec);
 scene.background=new T.Color(0xe0d8c7);
 const light=new T.DirectionalLight(0xfff7e7,2.2);
 light.position.set(-3,6,4);
 scene.add(light,new T.HemisphereLight(0xfff6ed,0xffedda,1.85),item);
 const rig=person(scene,Number(actor?.avatar)||0,Number(actor?.look)||0,'',true);
 const clip=spec.motion,angles=accessAngles(item,spec),times=trialTimes(clip);
 const size=item.userData.size,sit=seated(spec),moving=probes(item);
 const pose=t=>{
  relax(rig);perform(rig,item,clip,t);rig.node.updateWorldMatrix(true,true)
 };
 function position(stance){
  clip.review=stance;
  const gap=sit?0:standOff(motionRadius(spec,size),stance.angle);
  rig.node.position.set(gap*Math.sin(stance.angle),0,gap*Math.cos(stance.angle));
  rig.node.rotation.y=sit?0:stance.angle+Math.PI
 }
 try{
  let best,tries=0;
  // Search approach directions and posture without changing the authored action.
  const candidates=sit?[[0,0,0]]:[[0,0,0],[0,-.065,8],[0,.08,-8],[1,0,0],[2,0,0],[3,0,0],
    [1,-.06,8],[2,-.06,8],[1,.09,-6],[2,.09,-6],[4,0,0],[5,0,0]];
  for(const [index,offset,lean] of candidates){
   const stance={angle:angles[index],offset,lean};
   position(stance);
   const data=examine(rig,item,clip,times,pose,moving);tries++;
   if(!best||!data.bad||data.score<best.score)best={...data,...stance};
   if(!data.bad)break;
   await pause()
  }
  position({angle:best.angle,offset:best.offset,lean:best.lean});
  const center=rig.node.position.clone().multiplyScalar(.4);center.y=Math.max(1.15,size.y*.5);
  const image=photo(scene,pose,best.shots,best.angle,center,Math.max(1.46,size.length()*.52));
  return {...best,tries,image}
 }finally{
  resetJoint(item);
  scene.traverse(o=>{
   if(o.geometry?.userData.merged)o.geometry.dispose();
   if(o.material?.userData.roomOnly&&!o.material.map)o.material.dispose()
  })
 }
}
