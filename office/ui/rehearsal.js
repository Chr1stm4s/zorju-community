// Test the same rig, mesh transforms and solver used by the office, off camera.
import * as T from './three.module.js';
import {trialPerson} from './room.js';
import {seated,furnishing} from './solids.js';
import {fitsHere,accessAngles,standOff,motionRadius} from './layout.js';
import {inspector} from './guard.js';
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
async function examine(rig,item,clip,times,pose,alive){
 let paired=0,peak=0,collision='',at=0,miss=0,grips=0,worst=0,which='',jumps=0,prev;
 const shots=[],active=[];
 // Keep only a bounded display history, without skipping a single physics test.
 function remember(list,t){
  if(list.length>=2048)list.splice(0,list.length,...list.filter((_,i)=>i%2===0));
  list.push(t)
 }
 const surfaces=item.surfaces;
 const check=inspector(item,clip);
 const effect=clip.mechanism;
 const travel=(effect?.groups||(effect?[effect]:[])).flatMap(group=>
  group.parts.map(id=>({id,group,spin:0,lift:0})));
 let frames=0,subframes=0,between=false,meshes=0,part=-1,resume=performance.now();
 for(const t of times){
  if(performance.now()-resume>12){
   await pause();
   if(!alive(frames))throw Error('cancelled');
   resume=performance.now()
  }
  frames++;
  pose(t);
  for(const metric of travel){
   const joint=item.joints.get(metric.id);
   if(!joint)continue;
   metric.spin=Math.max(metric.spin,Math.sign(metric.group.rotation)*joint.rotation.y*180/Math.PI);
   metric.lift=Math.max(metric.lift,(joint.position.y-joint.userData.origin.y)*100)
  }
  const hit=check(rig,t),hands=hit.hands;
  subframes+=hit.extra;
  if(hit.between)between=true;
  meshes=Math.max(meshes,hit.meshes);
  if(hit.peak>peak){peak=hit.peak;collision=hit.collision;at=t;part=hit.part}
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
  if(touched)remember(shots,t);
  if(t>.5&&s>.1&&b!==a)remember(active,t)
 }
 const poses=active.length?active:[0];
 // Show the working arc. Avoid using the same neutral stance for the first
 // and last panel when a single object is held throughout the gesture.
 const contactSpan=shots.length>=3&&shots.at(-1)-shots[0]>.3;
 const sequence=contactSpan?shots:poses;
 const middle=shots.length?shots[Math.floor(shots.length/2)]:poses[Math.floor(poses.length/2)];
 const claim=clip.frames.some(f=>[f.left,f.right].some(h=>h[0]>=0&&h[3]<=0));
 if(claim&&!grips){miss=1;which='missing contact samples'}
 // Check the actual animated assembly, independently of both the hand grip and the caption.
 const required=effect?.groups?1:.9;
 const mechanismMissing=!!effect&&(!travel.length||travel.some(m=>
  m.spin+.001<Math.abs(m.group.rotation)*required||m.lift+.001<m.group.lift*required));
 const bad=peak>0||miss>0||jumps>0||mechanismMissing;
 const score=peak*12+miss/Math.max(1,grips)+worst*2+jumps*.15;
 return {bad,mechanismMissing,score,paired,frames,subframes,between,meshes,part,miss,grips,jumps,which,peak,collision,at,worst,
  shots:[sequence[Math.floor(sequence.length*.12)],middle,sequence[Math.floor(sequence.length*.88)]].sort((x,y)=>x-y)}
}
export async function rehearse(spec,actor,alive=()=>true){
 const scene=new T.Scene(),item=furnishing(spec);
 scene.background=new T.Color(0xe0d8c7);
 const light=new T.DirectionalLight(0xfff7e7,2.2);
 light.position.set(-3,6,4);
 scene.add(light,new T.HemisphereLight(0xfff6ed,0xffedda,1.85),item);
 const rig=trialPerson(scene,actor);
 const clip=spec.motion,angles=accessAngles(item,spec);
 const size=item.userData.size,sit=seated(spec);
 const pose=t=>{
  relax(rig);perform(rig,item,clip,t)
 };
 function position(stance){
  clip.review=stance;
  const gap=sit?0:standOff(motionRadius(spec,size),stance.angle);
  rig.node.position.set(gap*Math.sin(stance.angle),0,gap*Math.cos(stance.angle));
  rig.node.rotation.y=sit?0:stance.angle+Math.PI
 }
 try{
  const stance=spec.stance||{angle:angles[0],offset:0,lean:0};
  position(stance);
  const data=await examine(rig,item,clip,trialTimes(clip),pose,alive);
  if(spec.libraryId&&!fitsHere(spec.libraryId,size,spec,item)){
   data.bad=true;data.collision='room clearance'
  }
  const best={...data,...stance};
  const center=rig.node.position.clone().multiplyScalar(.4);center.y=Math.max(1.15,size.y*.5);
  const image=photo(scene,t=>{pose(t);rig.node.updateWorldMatrix(true,true)},best.shots,best.angle,center,Math.max(1.46,size.length()*.52));
  return {...best,tries:1,image}
 }finally{
  resetJoint(item);
  scene.traverse(o=>{
   if(o.geometry?.userData.merged)o.geometry.dispose();
   if(o.material?.userData.roomOnly&&!o.material.map)o.material.dispose()
  })
 }
}
