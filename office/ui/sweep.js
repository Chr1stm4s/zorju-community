// All measurements are in furniture-local metres. Broad-phase boxes never
// assert a collision. Only the rendered triangle surfaces may do that.
import * as T from './three.module.js';
import {capturePose,bodyPath} from './body-path.js';
import {intersectsMesh} from './mesh-contact.js';
const V=T.Vector3,eps=1e-6;
const points=new WeakMap();
function vertices(s){
 let list=points.get(s);
 if(!list){
  const attr=s.vertices||s.geometry.attributes.position;
  const seen=new Set();list=[];
  for(let i=0;i<attr.count;i++){
   const v=new V().fromBufferAttribute(attr,i),key=v.toArray().join(',');
   if(!seen.has(key)){seen.add(key);list.push(v)}
  }
  points.set(s,list)
 }
 return list
}
// Furthest point of a transformed mesh in direction d. Use M-transpose
// for the direction, including non-uniform scales on the avatar.
function support(a,d){
 const e=a.m.elements;
 const x=e[0]*d.x+e[1]*d.y+e[2]*d.z,y=e[4]*d.x+e[5]*d.y+e[6]*d.z,z=e[8]*d.x+e[9]*d.y+e[10]*d.z;
 let best=-Infinity,point;
 for(const p of vertices(a.s)){
  const value=p.x*x+p.y*y+p.z*z;
  if(value>best){best=value;point=p}
 }
 return point.clone().applyMatrix4(a.m)
}
function extreme(a,d){
 const p=support(a.from,d),q=support(a.to,d);
 return p.dot(d)>q.dot(d)?p:q
}
// Search for a separating plane between the swept convex hulls. A failed
// search means "subdivide", never "hit" (important for holes and grazing).
// Decompose a torus along its tubular segments. The convex hull of the
// whole mesh would seal the opening even when a spindle can pass through.
const sectors=new WeakMap();
function arcs(span){
 const s=span.from.s,n=s.ringSegments;
 if(!n)return [span];
 if(!sectors.has(s)){
  const buckets=Array.from({length:n},()=>[]);
  for(let i=0;i<s.vertices.count;i++){
   buckets[Math.floor(i/6)%n].push(s.vertices.getX(i),s.vertices.getY(i),s.vertices.getZ(i))
  }
  sectors.set(s,buckets.map(values=>{
   const vertices=new T.Float32BufferAttribute(values,3);
   return {vertices,box:new T.Box3().setFromBufferAttribute(vertices)}
  }))
 }
 return sectors.get(s).map(piece=>{
  const convert=p=>snapshot(piece,p.m,p.r);
  return swept(convert(span.from),convert(span.to))
 })
}
export function separated(a,b,limit=eps){
 if(planeGap(a,b,limit))return true;
 if(!a.from.s.ringSegments&&!b.from.s.ringSegments)return false;
 const right=arcs(b);
 return arcs(a).every(x=>right.every(y=>planeGap(x,y,limit)))
}
function planeGap(a,b,limit){
 const d=b.box.getCenter(new V()).sub(a.box.getCenter(new V()));
 // Retain a simplex rather than just its closest point. At shallow
 // contacts an edge-only search can oscillate between adjacent faces.
 let simplex=[],distance=Infinity;
 const zero=new V(),triangle=new T.Triangle();
 for(let k=0;k<24;k++){
  if(d.lengthSq()<1e-20)return false;
  d.normalize();
  const p=extreme(a,d).sub(extreme(b,d.clone().negate()));
  if(p.dot(d)+a.pad+b.pad<=limit)return true;
  let closest=p,face=[p];
  for(let i=0;i<simplex.length;i++){
   const q=simplex[i],edge=q.clone().sub(p);
   if(edge.lengthSq()<1e-20)return false;
   const onEdge=p.clone().addScaledVector(edge,T.MathUtils.clamp(-p.dot(edge)/edge.lengthSq(),0,1));
   if(onEdge.lengthSq()<closest.lengthSq()){closest=onEdge;face=[p,q]}
   for(let j=0;j<i;j++){
    triangle.set(p,q,simplex[j]);
    if(triangle.getArea()<1e-16)continue;
    const onFace=triangle.closestPointToPoint(zero,new V());
    if(onFace.lengthSq()<closest.lengthSq()){closest=onFace;face=[p,q,simplex[j]]}
   }
  }
  if(closest.lengthSq()>=distance)return false;
  distance=closest.lengthSq();simplex=face;
  d.copy(closest).negate()
 }
 return false
}

export function snapshot(s,m,r=null){
 return {s,m,r,box:s.box.clone().applyMatrix4(m)}
}
export function swept(from,to){
 const a=from.m.elements,b=to.m.elements;
 const shift=Math.hypot(a[12]-b[12],a[13]-b[13],a[14]-b[14]);
 let angle=0,yaw=false;
 if(from.r){
  const dx=Math.abs(from.r.x-to.r.x),dz=Math.abs(from.r.z-to.r.z);
  angle=dx+Math.abs(from.r.y-to.r.y)+dz;
  yaw=dx+dz<1e-10&&Math.abs(to.r.x)<1e-10
 }else{
  // Bound changes of the visible actor frame, including eye scaling.
  for(let i=0;i<12;i++)angle+=(a[i]-b[i])**2;
  angle=Math.sqrt(angle)
 }
 const bounds=from.s.box;
 const radius=Math.hypot(...['x','y','z'].map(k=>Math.max(Math.abs(bounds.min[k]),Math.abs(bounds.max[k]))));
 const travel=shift+angle*radius+(from.s.extension?Math.abs(a[5]-b[5]):0);
 // Bound the arc outside the chord, using unwrapped angles so a full turn
 // with identical endpoint matrices is still investigated.
 const pad=radius*Math.min(2,angle*angle/8);
 const box=from.box.clone().union(to.box);
 if(pad)box.expandByVector(new V(pad,yaw?0:pad,pad));
 return {from,to,box,pad,travel}
}
function overlap(a,b){
 return Math.min(a.max.x,b.max.x)-Math.max(a.min.x,b.min.x)>eps&&
        Math.min(a.max.y,b.max.y)-Math.max(a.min.y,b.min.y)>eps&&
        Math.min(a.max.z,b.max.z)-Math.max(a.min.z,b.min.z)>eps
}
const relative=new T.Matrix4();
function intersects(a,b){
 return overlap(a.box,b.box)&&intersectsMesh(a.s,b.s,relative.copy(b.m).invert().multiply(a.m))
}
function rigid(track,node){
 if(!track||!node)return '';
 const keys=track.keys.map(k=>k.slice(0,7));
 const yawOnly=keys.every(k=>!k[1]&&!k[3]);
 const origin=node.userData.origin;
 // Compliant (pressure-driven) pieces have individual hand timelines.
 if(keys.every(k=>k.slice(1).every(x=>x===0)))return 'pressure'+track.part;
 return JSON.stringify([keys,yawOnly?[origin.x,origin.z]:origin.toArray()])
}
function bodyParts(item,rig){
 const base=item.matrixWorld.clone().invert();
 if(rig.node.parent)base.multiply(rig.node.parent.matrixWorld);
 return capturePose(rig,base)
}
export function mechanismCheck(item,clip){
 const tracks=new Map((clip.tracks||[]).map(t=>[t.part,t]));
 const ids=[...item.joints.keys()],pairs=[];
 const groups=item.surfaces.map((s,i)=>rigid(tracks.get(i),item.joints.get(i)));
 const held=new Set(clip.frames.flatMap(f=>[f.left[0],f.right[0]]));
 const rest=item.surfaces.map((s,i)=>{
  const m=new T.Matrix4();
  if(item.joints.has(i)){
   m.makeTranslation(s.node.userData.origin);
   if(s.extension)m.scale(new V(1,.0000001,1))
  }
  else if(s.node!==item){s.node.updateMatrix();m.copy(s.node.matrix)}
  return snapshot(s,m,new V())
 });
 for(const i of ids){
  for(let j=0;j<rest.length;j++){
   if(i===j||(item.joints.has(j)&&i>j)||groups[i]&&groups[i]===groups[j])continue;
   const a=rest[i],b=rest[j];
   // A button has a short stroke inside its mounting face. Bind this
   // exception only to a support already touching the button at rest.
   const keys=tracks.get(i)?.keys;
   const button=held.has(i)&&!item.joints.has(j)&&keys?.every(k=>
      !k[1]&&!k[2]&&!k[3]&&Math.hypot(k[4],k[5],k[6])<=2.01);
   if(button&&a.box.clone().expandByScalar(eps).intersectsBox(b.box)){
    const dims=a.box.getSize(new V()),other=b.box.getSize(new V());
    if(Math.min(dims.x,dims.y,dims.z,other.x,other.y,other.z)>.022&&
       (intersects(a,b)||touching(a,b)))continue
   }
   const joined=intersects(a,b);
   // A circular journal already seated on a concentric circular spindle
   // can turn about that axis. No off-axis rotation or translation qualifies.
   if(joined&&a.s.circular&&b.s.circular&&!item.joints.has(j)&&keys?.every(k=>
       !k[1]&&!k[3]&&!k[4]&&!k[5]&&!k[6])&&keys.some(k=>k[2])){
    const p=a.box.getCenter(new V()),q=b.box.getCenter(new V()),pivot=a.s.node.userData.origin;
    if(Math.hypot(p.x-q.x,p.z-q.z,p.x-pivot.x,p.z-pivot.z)<eps)continue
   }
   pairs.push({i,j,joined})
  }
 }
 function capture(rig){
  const parts=rest.slice();
  for(const i of ids){
   const s=item.surfaces[i],n=s.node;
   parts[i]=snapshot(s,n.matrix.clone(),new V(n.rotation.x,n.rotation.y,n.rotation.z))
  }
  return {parts,actor:bodyParts(item,rig)}
 }
 function hit(frame,t){
  for(const {i,j,joined} of pairs){
   const a=frame.parts[i],b=frame.parts[j];
   if(!intersects(a,b))continue;
   if(joined&&jointContact(rest[i],rest[j],a,b))continue;
   const depth=a.box.clone().intersect(b.box).getSize(new V());
   return {collision:'part '+i+' into '+j,part:i,at:t,peak:Math.max(eps,Math.min(depth.x,depth.y,depth.z))}
  }
 }
 function split(x,y){
  const parts=x.parts.map((s,i)=>s===y.parts[i]?staticSweep[i]:swept(s,y.parts[i]));
  for(const {i,j,joined} of pairs){
   const a=parts[i],b=parts[j];
   // A telescoping rod ends at the underside of its driver. Compare in
   // the driver's moving frame: the y offsets cancel at every instant
   // for yaw-only movement, including a clamped rod at the lower stop.
   if(b.from.s.extension&&a.from.s.node===item.lift.driver&&
      [a.from,a.to].every(p=>!p.r.x&&!p.r.z)&&
      a.from.box.min.y>=b.from.box.max.y-eps&&a.to.box.min.y>=b.to.box.max.y-eps)continue;
   if(!a.travel&&!b.travel)continue; // Endpoints already checked against the triangles.
   if(joined&&jointContact(rest[i],rest[j],a.from,b.from)&&jointContact(rest[i],rest[j],a.to,b.to)
      &&a.travel+b.travel<.004)continue;
   if(overlap(a.box,b.box)&&!separated(a,b)){
    // No minimum travel or time step can prove two moving parts clear.
    // Subdivide until separated or conservatively block at numerical precision.
    return {part:i,collision:'unresolved clearance '+i+' / '+j}
   }
  }
  // Include the floor and all visible actor meshes, even if the object
  // itself did not move. Re-solve IK at the actual intermediate times.
  for(const i of ids){
   const span=parts[i];
   if(span.box.min.y>=-.001)continue;
   const low=extreme(span,new V(0,-1,0)).y;
   if(low-span.pad<-.001)return {part:i,collision:'unresolved floor clearance '+i}
  }
  for(const a of bodyPath(x.actor,y.actor).spans){
   for(const b of parts){
    if(!a.travel&&!b.travel||!overlap(a.box,b.box))continue;
    if(!separated(a,b))return true
   }
  }
  return false
 }
 const staticSweep=rest.map(s=>swept(s,s));
 return {capture,hit,split}
}
function touching(a,b){
 const towards=b.box.getCenter(new V()).sub(a.box.getCenter(new V())).setLength(.00005);
 const m=a.m.clone();m.setPosition(new V().setFromMatrixPosition(m).add(towards));
 return intersects(snapshot(a.s,m),b)
}
function jointContact(a0,b0,a,b){
 // A pre-assembled overlap is legal while the same relative pose is
 // maintained. A new crossing cannot be excused by mere overlap at t=0.
 const base=b0.m.clone().invert().multiply(a0.m);
 const now=b.m.clone().invert().multiply(a.m);
 return base.elements.every((n,i)=>Math.abs(n-now.elements[i])<eps)
}
