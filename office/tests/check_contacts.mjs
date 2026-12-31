// Node.js 22+. Verify rendered palms against all triangles independently of the contact tree.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import * as T from '../ui/three.module.js';
import {furnishing} from '../ui/solids.js';
import {duration,perform,relax,resetJoint,sample} from '../ui/motion.js';
globalThis.document={getElementById:()=>null};
const {motionRadius,standOff,accessAngles}=await import('../ui/layout.js');
const V=T.Vector3;
const triangle=new T.Triangle(),hit=new V();
function gap(surface,point){
 const p=surface.node.worldToLocal(point.clone()),v=surface.vertices;
 let min=Infinity;
 for(let i=0;i<v.count;i+=3){
  triangle.a.fromBufferAttribute(v,i);
  triangle.b.fromBufferAttribute(v,i+1);
  triangle.c.fromBufferAttribute(v,i+2);
  triangle.closestPointToPoint(p,hit);
  min=Math.min(min,p.distanceTo(hit))
 }
 return min-.11
}
function group(parent,x=0,y=0,z=0){
 const node=new T.Group();parent?.add(node);node.position.set(x,y,z);return node
}
function check(spec,scale=1,turn=0){
 const scene=group(),root=group(scene),item=furnishing(spec);
 scene.scale.setScalar(scale);scene.rotation.y=turn;
 scene.add(item);
 const clip=spec.motion,angle=accessAngles(item,spec)[0];
 const dist=standOff(motionRadius(spec,item.userData.size),angle);
 root.position.set(dist*Math.sin(angle),0,dist*Math.cos(angle));root.rotation.y=angle+Math.PI;
 const body=group(root),a={body,head:group(body),arms:[],legs:[]};
 for(const side of [-1,1]){
  const arm=group(body,side*.317,.497);
  arm.userData.elbow=group(arm,0,-.29);arm.userData.palm=group(arm.userData.elbow,0,-.26);
  a.arms.push(arm)
 }
 let worst=Infinity,frames=0;
 const near=[0,0],moving=new Set(),poses=new Set();
 for(let t=0;t<duration(clip);t+=1/30){
  relax(a);perform(a,item,clip,t);frames++;
  const pose=sample(clip,t);
  for(const [id,part] of item.joints){
   if(part.rotation.toArray().slice(0,3).some(Boolean)||part.position.distanceTo(part.userData.origin)>0) moving.add(id)
  }
  const hands=a.arms.map(arm=>arm.userData.palm.getWorldPosition(new V()));
  assert.ok(hands[0].distanceTo(hands[1])/scale>=.219,'palms overlap at '+t);
  for(const [j,point] of hands.entries()){
   const gaps=item.surfaces.map(s=>gap(s,point));
   worst=Math.min(worst,...gaps);
   const key=j?'right':'left';
   if(['left','right'].some(k=>gaps[pose.b[k][0]]<.008))near[j]++;
   poses.add(point.toArray().map(n=>n.toFixed(3)).join())
  }
 }
 console.log(spec.name,{frames,near,worst,moving:[...moving],poses:poses.size});
 assert.ok(worst>=-.0002,'hand intersects geometry');
 assert.ok(poses.size>12);
 resetJoint(item);
 for(const part of item.joints.values()){
  assert.ok(part.position.equals(part.userData.origin));
  assert.equal(part.material.emissiveIntensity,0);
  assert.equal(part.rotation.x,0)
 }
 return {near,moving}
}
const block=(shape,center,size)=>({shape,center,size,tilt:0,color:'#d5a645'});
const parts=[block('box',[0,3,0],[74,6,35]),block('cylinder',[0,32,0],[15,56,15]),
 block('round',[0,60,0],[80,8,40]),block('cylinder',[-17,66,0],[28,5,28]),block('cylinder',[17,66,0],[28,5,28])];
const tracks=[3,4].map((part,j)=>({part,pivot:[0,0,0],keys:Array.from({length:j?7:11},(_,k)=>
 [j?600:380,0,k*22,0,0,k%2?-2:0,0,40,120*k%360])}));
const frames=Array.from({length:14},(_,i)=>({ms:320,left:[3,0,0,i%2?0:20],right:[4,0,0,i%2?20:0],body:[17,0,6],look:[20,0]}));
const spec={parts,name:'two controls',size:'medium',use:'motion',motion:{frames,tracks,support:'floor',cycles:1}};
for(const size of ['medium','small'])for(const scale of [1,.76]){
 const {near,moving}=check({...spec,size},scale,scale===1?0:1.6);
 assert.equal(moving.size,2);assert.ok(near.every(n=>n>4),'both hands must reach their controls')
}
for(const path of process.argv.slice(2))check(JSON.parse(readFileSync(path,'utf8')))
