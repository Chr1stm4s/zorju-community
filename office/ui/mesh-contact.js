// Test the triangles drawn by Three.js, including scaled meshes and hollow details.
// Trees stay in geometry space. A frame only transforms boxes until a pair overlaps.
import * as T from './three.module.js';
import {tree} from './contact.js';

const V=T.Vector3,eps=1e-7,cache=new WeakMap();
export function surface(geometry){
 let s=cache.get(geometry);
 if(!s){
  geometry.computeBoundingBox();
  s={box:geometry.boundingBox,geometry};
  cache.set(geometry,s)
 }
 return s
}
function hierarchy(s){
 if(!s.tree){
  const g=s.geometry;
  s.tree=tree(s.vertices||(g.index?g.toNonIndexed():g).attributes.position)
 }
 return s.tree
}
const na=new V(),nb=new V(),axis=new V(),ab=new V(),ac=new V();
function normal(t,out){
 return out.crossVectors(ab.subVectors(t.b,t.a),ac.subVectors(t.c,t.a)).normalize()
}
// Intersect each triangle with the other face plane. Their intervals along
// the common line must overlap in the interior. Tangent contact is allowed.
function slice(t,n,p,out){
 const d=n.dot(p),x=n.dot(t.a)-d,y=n.dot(t.b)-d,z=n.dot(t.c)-d;
 if(Math.min(x,y,z)>=-eps||Math.max(x,y,z)<=eps)return false;
 const a=axis.dot(t.a),b=axis.dot(t.b),c=axis.dot(t.c);
 let lo=Infinity,hi=-Infinity;
 if(x*y<=0){const v=a+(b-a)*x/(x-y);lo=Math.min(lo,v);hi=Math.max(hi,v)}
 if(y*z<=0){const v=b+(c-b)*y/(y-z);lo=Math.min(lo,v);hi=Math.max(hi,v)}
 if(z*x<=0){const v=c+(a-c)*z/(z-x);lo=Math.min(lo,v);hi=Math.max(hi,v)}
 out[0]=lo;out[1]=hi;
 return true
}
const first=[],second=[];
function crosses(a,b){
 axis.crossVectors(normal(a,na),normal(b,nb));
 if(axis.lengthSq()<1e-16)return false;
 axis.normalize();
 return slice(a,nb,b.a,first)&&slice(b,na,a.a,second)&&
  Math.min(first[1],second[1])-Math.max(first[0],second[0])>eps
}
const box=new T.Box3(),tri=new T.Triangle();
function cut(source,target,matrix){
 box.copy(source.box).applyMatrix4(matrix);
 if(!box.intersectsBox(target.box))return false;
 if(!source.list)return cut(source.a,target,matrix)||cut(source.b,target,matrix);
 if(!target.list)return cut(source,target.a,matrix)||cut(source,target.b,matrix);
 for(const face of source.list){
  tri.copy(face);
  tri.a.applyMatrix4(matrix);tri.b.applyMatrix4(matrix);tri.c.applyMatrix4(matrix);
  if(!target.box.intersectsTriangle(tri))continue;
  for(const other of target.list)if(crosses(tri,other))return true
 }
 return false
}
// A completely enclosed solid need not cross any faces. Count distinct ray
// intersections to handle shared triangle edges and the hole in a torus.
const ray=new T.Ray(new V(),new V(.42319,.73137,.53527).normalize()),hit=new V(),hits=[];
function collect(node){
 if(!ray.intersectsBox(node.box))return;
 if(!node.list){collect(node.a);collect(node.b);return}
 for(const t of node.list){
  if(ray.intersectTriangle(t.a,t.b,t.c,false,hit)){
   const d=hit.distanceTo(ray.origin);
   if(!hits.some(v=>Math.abs(d-v)<eps))hits.push(d)
  }
 }
}
function inside(root,point){
 if(!root.box.containsPoint(point))return false;
 ray.origin.copy(point);
 hits.length=0;
 collect(root);
 return hits.length%2===1&&hits.every(d=>d>eps)
}
const probe=new V(),reverse=new T.Matrix4();
function enclosed(a,b,matrix){
 // One connected primitive per surface. Probe just inside the first face
 // as well as vertices, so identical closed shells count as overlap.
 let leaf=a;
 while(!leaf.list)leaf=leaf.a;
 for(const t of leaf.list){
  if(inside(b,probe.copy(t.a).applyMatrix4(matrix)))return true
 }
 const t=leaf.list[0];
 return !!t&&inside(b,t.getMidpoint(probe).addScaledVector(normal(t,na),-4*eps).applyMatrix4(matrix))
}
export function intersectsMesh(a,b,matrix){
 const source=hierarchy(a),target=hierarchy(b);
 return cut(source,target,matrix)||enclosed(source,target,matrix)||
  enclosed(target,source,reverse.copy(matrix).invert())
}
function label(rig,node){
 for(let p=node;p;p=p.parent){
  if(p===rig.head)return 'head / hair / accessory';
  for(let i=0;i<2;i++){
   const side=i?'right ':'left ',arm=rig.arms[i],leg=rig.legs[i];
   if(p===arm.userData.palm)return side+'palm';
   if(p===arm.userData.elbow)return side+'forearm';
   if(p===arm)return side+'sleeve';
   if(p===leg.userData.knee)return side+'shin / shoe';
   if(p===leg)return side+'thigh'
  }
 }
 return 'torso / clothing'
}
export function actorCheck(){
 const bounds=[],actorBox=new T.Box3(),overlap=new T.Box3(),size=new V();
 const matrix=new T.Matrix4(),relative=new T.Matrix4(),inv=new T.Matrix4();
 const palms=[new T.Matrix4(),new T.Matrix4()];
 return (rig,surfaces)=>{
  inv.copy(rig.body.matrixWorld).invert();
  for(let i=0;i<surfaces.length;i++){
   const s=surfaces[i];
   (bounds[i]??=new T.Box3()).copy(s.box).applyMatrix4(s.toBody)
  }
  let peak=0,collision='',part=-1,count=0;
  // Only the body subtree belongs to the avatar. Its planar ground shadow
  // is a sibling. Include visible hair, hats, glasses, clothing and props.
  rig.body.traverseVisible(node=>{
   if(!node.isMesh||!node.material.visible)return;
   count++;
   const a=surface(node.geometry);
   matrix.multiplyMatrices(inv,node.matrixWorld);
   actorBox.copy(a.box).applyMatrix4(matrix);
   for(let i=0;i<surfaces.length;i++){
    if(!actorBox.intersectsBox(bounds[i]))continue;
    const s=surfaces[i];
    relative.multiplyMatrices(s.local,matrix);
    if(!intersectsMesh(a,s,relative))continue;
    // Box overlap is only a severity estimate for ranking confirmed collisions.
    overlap.copy(actorBox).intersect(bounds[i]).getSize(size);
    const severity=Math.max(eps,Math.min(size.x,size.y,size.z));
    if(severity>peak){peak=severity;part=i;collision=label(rig,node)}
   }
  });
  const [left,right]=rig.arms.map((arm,i)=>{
   const node=arm.userData.palm;
   palms[i].multiplyMatrices(inv,node.matrixWorld);
   return node.isMesh?surface(node.geometry):null
  });
  if(left&&right&&intersectsMesh(left,right,relative.copy(palms[1]).invert().multiply(palms[0]))){
   if(!peak){peak=eps;collision='hands'}
  }
  return {peak,collision,part,count}
 }
}
