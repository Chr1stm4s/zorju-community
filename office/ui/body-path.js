// A pose is local translations, shortest-arc joint rotations and local scales.
// World endpoint boxes alone miss the arc of a hand about a shoulder.
import * as T from './three.module.js';
import {surface} from './mesh-contact.js';
const V=T.Vector3,identity=new T.Matrix4();
const radii=new WeakMap();
function radius(s){
 if(!radii.has(s)){
  const {min,max}=s.box;
  radii.set(s,Math.hypot(...['x','y','z'].map(k=>Math.max(Math.abs(min[k]),Math.abs(max[k])))))
 }
 return radii.get(s)
}
export function capturePose(rig,base=identity){
 const nodes=new Map(),meshes=new Map(),box=new T.Box3();
 function walk(node,parent,visible){
  if(node.userData.ignoreClearance||node.userData.particle)return;
  node.updateMatrix();
  const m=new T.Matrix4().multiplyMatrices(parent?parent.m:base,node.matrix);
  const state={node,parent,m,p:node.position.clone(),rotation:node.rotation.clone(),q:node.quaternion.clone(),k:node.scale.clone(),visible:node.visible};
  nodes.set(node,state);
  visible=visible&&node.visible;
  if(visible&&node.isMesh&&node.material.visible){
   const s=surface(node.geometry),bounds=s.box.clone().applyMatrix4(m);
   meshes.set(node,{s,m,box:bounds,state});box.union(bounds)
  }
  for(const child of node.children)walk(child,state,visible)
 }
 walk(rig.node,null,true);
 return {nodes,meshes,box}
}
export function restorePose(pose){
 for(const {node,p,rotation,k,visible} of pose.nodes.values()){
  node.position.copy(p);node.rotation.copy(rotation);node.scale.copy(k);node.visible=visible
 }
}
function maxAxis(k){return Math.max(Math.abs(k.x),Math.abs(k.y),Math.abs(k.z))}
// Propagate bounds on |x|, |x'| and |x''| from the mesh to its root,
// for x_parent = translation + rotation * scale * x_child. The maximum
// chord error on a unit interval is bounded by max |x''| / 8.
function arc(a,b){
 let r=radius(b.s),v=0,h=0;
 for(let p=a.state,q=b.state;q;p=p.parent,q=q.parent){
  const turn=p.q.equals(q.q)?0:p.q.angleTo(q.q);
  const scale=Math.max(maxAxis(p.k),maxAxis(q.k));
  const change=Math.max(Math.abs(p.k.x-q.k.x),Math.abs(p.k.y-q.k.y),Math.abs(p.k.z-q.k.z));
  const d=scale*v+change*r;
  h=scale*h+2*change*v+2*turn*d+turn*turn*scale*r;
  v=d+turn*scale*r+p.p.distanceTo(q.p);
  r=scale*r+Math.max(p.p.length(),q.p.length())
 }
 return {pad:h/8,travel:v}
}
export function bodyPath(before,after){
 const spans=[],box=new T.Box3();
 function add(from,to){
  const {pad,travel}=from===to?{pad:0,travel:0}:arc(from,to);
  const bounds=from.box.clone().union(to.box).expandByScalar(pad);
  box.union(bounds);
  spans.push({from,to,box:bounds,pad,travel})
 }
 for(const [node,end] of after.meshes)add(before?.meshes.get(node)||end,end);
 // A prop can appear or disappear. Include its visible endpoint and
 // never pair meshes by traversal order or by shared geometry.
 if(before)for(const [node,start] of before.meshes)if(!after.meshes.has(node))add(start,start);
 return {spans,box,offset:new V()}
}
