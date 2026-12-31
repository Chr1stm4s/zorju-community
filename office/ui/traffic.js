// Local steering and pose search. Each accepted path remains reserved
// until everyone has taken a turn. A swap cannot cross a previous path.
import * as T from './three.module.js';
import {capturePose,restorePose,bodyPath} from './body-path.js';
import {conflict} from './room-space.js';

function combine(paths){
 if(paths.length===1)return paths[0];
 const box=new T.Box3(),spans=[];
 for(const path of paths){box.union(path.box);spans.push(...path.spans)}
 return {box,spans,offset:new T.Vector3()}
}
export class Traffic{
 constructor(){
  this.poses=new Map();this.reserved=new Map();this.objects=[];
 }
 reset(){this.poses.clear()}
 begin(people,objects,spawn){
  this.objects=objects;
  this.reserved.clear();
  for(const a of this.poses.keys()){
   if(!people.includes(a))this.poses.delete(a);
   else this.reserved.set(a,bodyPath(null,this.poses.get(a)))
  }
  // New hires and rebuilt rooms have no previous animation interval.
  // Find disjoint entry poses before displaying the first frame.
  for(const a of people){
   if(this.poses.has(a))continue;
   a.node.visible=true;
   let pose=capturePose(a);
   const first=pose;
   for(let k=0;this.blocker(a,bodyPath(null,pose));k++){
    const next=spawn(a,k);
    if(!next){restorePose(first);a.node.visible=false;break}
    a.node.position.set(next.x,0,next.z);
    pose=capturePose(a)
   }
   if(!a.node.visible)continue;
   this.poses.set(a,pose);this.reserved.set(a,bodyPath(null,pose))
  }
 }
 blocker(a,path,using=false){
  for(const [other,volume] of this.reserved){
   if(other!==a&&conflict(path,volume))return {other}
  }
  for(const object of this.objects){
   const owned=object.part&&object.part===a.visit?.part;
   // Active mechanisms run a synchronized joint/actor check in guard.js.
   // Bystanders must stay clear even between keys of that mechanism.
   if(owned&&using)continue;
   const volume=owned&&object.part.spec?.use==='motion'?object.rest:object.volume;
   if(conflict(path,volume))return {object}
  }
  return null
 }
 // A short look-ahead keeps two head-on walkers on opposite sides.
 steer(a,dx,dz,ignore){
  const pos=a.node.position;
  let risk=0;
  for(const other of this.poses.keys()){
   if(a===other||other===ignore)continue;
   const x=other.node.position.x-pos.x,z=other.node.position.z-pos.z;
   const ahead=x*dx+z*dz,side=x*dz-z*dx;
   if(ahead<0||ahead>2.6||Math.abs(side)>1.34)continue;
   const weight=Math.min(1,(2.6-ahead)*1.2)*(1-Math.abs(side)/1.34);
   if(Math.abs(risk)<weight)risk=side<-.12?-weight:weight
  }
  return risk
 }
 resolve(a,{moving,using=false,entering=false,trace=[],walkable,dt,goal}){
  const old=this.poses.get(a),start=old.nodes.get(a.node).p;
  const wanted=capturePose(a),pos=a.node.position;
  const accept=(pose,path,action)=>{
   this.poses.set(a,pose);this.reserved.set(a,path);
   a.blockedTime=0;
   return action
  };
  let previous=old;
  const paths=[];
  for(const pose of [...trace,wanted]){
   paths.push(bodyPath(previous,pose));previous=pose
  }
  const intended=combine(paths);
  const hit=this.blocker(a,intended,using&&!entering);
  a.obstruction=hit?.object?.part;
  if(!hit)return accept(wanted,intended,'clear');
  if(entering&&!trace.length){
   // The first IK solve can rotate a wrist through a large angle.
   // Refine only ambiguous intervals. Reserve both halves, not just
   // the new sample, and never accept an unresolved branch.
   const pieces=[];
   const refine=(left,right,path,depth)=>{
    if(!this.blocker(a,path)){pieces.push(path);return true}
    if(!depth)return false;
    for(const [node,p] of left.nodes){
     const q=right.nodes.get(node);
     node.position.lerpVectors(p.p,q.p,.5);
     node.quaternion.slerpQuaternions(p.q,q.q,.5);
     node.scale.lerpVectors(p.k,q.k,.5);
     node.visible=p.visible&&q.visible
    }
    const mid=capturePose(a);
    return refine(left,mid,bodyPath(left,mid),depth-1)&&refine(mid,right,bodyPath(mid,right),depth-1)
   };
   const clear=refine(old,wanted,intended,8);
   restorePose(wanted);
   if(clear)return accept(wanted,combine(pieces),'reach')
  }
  // Never override an IK grip with an unverified arm correction.
  if(!using){
   const forward=Math.atan2(goal.x-start.x,goal.z-start.z);
   const dir=a.avoidSide||1;
   const step=Math.min(.14,dt*1.65);
   // Try keeping the route while folding elbows and shortening the stride,
   // then lower the head, turn the shoulders or move around the obstacle.
   for(const mode of ['tuck','duck','turn','short','side','other','back']){
    if(!moving&&['short','side','other','back'].includes(mode))break;
    restorePose(wanted);
    if(['short','side','other','back'].includes(mode))a.node.rotation.copy(old.nodes.get(a.node).rotation);
    const side=mode==='other'?-dir:dir;
    const detour=['side','other','back'].includes(mode);
    if(detour){
     const yaw=forward+(mode==='back'?2.25:1.36)*side;
     pos.set(start.x+step*Math.sin(yaw),0,start.z+step*Math.cos(yaw));
     if(!walkable(pos.x,pos.z))continue
    }
    if(mode==='short')pos.lerp(start,.68);
    a.body.rotation.y=(mode==='turn'||detour)? .43*side:0;
    if(mode==='duck'){
     a.head.rotation.x=.39;
     a.body.rotation.x=.19;
     a.body.position.y-=.07
    }
    for(const [i,arm] of a.arms.entries()){
     arm.rotation.set(.06,0,i?.025:-.025);
     arm.userData.elbow.rotation.x=-1.05;
     if(moving&&!goal.lower&&!goal.rise){
      const leg=a.legs[i];
      leg.rotation.x=mode==='duck'?-.4:leg.rotation.x*.21;
      leg.userData.knee.rotation.x=mode==='duck'?.8:Math.max(0,-leg.rotation.x)*.7
     }
    }
    const candidate=capturePose(a),path=bodyPath(old,candidate);
    if(this.blocker(a,path))continue;
    if(detour){a.avoidSide=side;a.goal=null}
    return accept(candidate,path,mode)
   }
   // Keep a certified orientation while yielding in a narrow passage.
   // Turn again only once there is room for the head and accessories.
   if(moving&&!goal.lower&&!goal.rise){
    const other=hit.other?.node.position;
    const away=other?Math.atan2(start.x-other.x,start.z-other.z):forward+Math.PI;
    for(const offset of [1.02,0,-1.02,1.52,-1.52]){
     restorePose(old);
     pos.x+=step*Math.sin(away+offset);pos.z+=step*Math.cos(away+offset);
     if(!walkable(pos.x,pos.z))continue;
     const candidate=capturePose(a),path=bodyPath(old,candidate);
     if(this.blocker(a,path))continue;
     a.goal=null;
     return accept(candidate,path,'yield')
    }
   }
  }
  // No certified pose. Keep every joint, including accessories, where
  // it was and let the path planner retry without losing the task.
  restorePose(old);
  a.blockedTime=(a.blockedTime||0)+dt;
  if(moving&&!goal.lower&&!goal.rise&&a.blockedTime>.45){
   a.avoidSide=-(a.avoidSide||1);a.blockedTime=0;a.goal=null
  }
  return 'wait'
 }
}
