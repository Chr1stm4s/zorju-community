// Reserve all independent playback phases, including parked and returning parts.
// A separating plane is a proof of clearance. Uncertain pairs stay reserved.
import * as T from './three.module.js';
import {compile} from './motion.js';
import {snapshot,swept,separated} from './sweep.js';

const V=T.Vector3,M=T.Matrix4,rad=Math.PI/180;
const cache=new WeakMap();
function build(part,yaw,parked){
 const {spec,item}=part,root=new M().makeRotationY(yaw);
 const spans=[],box=new T.Box3();
 function reserve(a,b=a){
  const span=swept(a,b);
  // Include rounding error even at a tangent, and any small non-yaw component.
  span.box.expandByScalar(1e-6);
  box.union(span.box);spans.push(span)
 }
 if(item?.surfaces){
  const {joints}=compile(spec.motion);
  const tracks=new Map(joints.map(track=>[item.joints.get(track.part),track]));
  for(const s of item.surfaces){
   const n=s.node,track=tracks.get(n);
   if(s.extension){
    const driver=tracks.get(item.lift.driver);
    const height=parked?1e-7:driver.keys.reduce((h,k)=>Math.max(h,k[5]*.01),1e-7);
    reserve(snapshot(s,root.clone().multiply(new M().makeScale(1,height,1).setPosition(n.userData.origin))));
   }else if(!track){
    const local=n===item?new M():new M().compose(n.position,n.quaternion,n.scale);
    reserve(snapshot(s,root.clone().multiply(local)))
   }else{
    const {initial,keys}=track;
    function pose(k){
     const r=new V(k[1],k[2],k[3]).multiplyScalar(rad);
     const pos=new V(k[4],k[5],k[6]).multiplyScalar(.01).add(n.userData.origin);
     const m=new M().makeRotationFromEuler(new T.Euler(r.x,r.y,r.z)).setPosition(pos);
     return snapshot(s,root.clone().multiply(m),r)
    }
    // Every coordinate uses the same easing parameter. Cover the whole chord
    // plus the angular curvature bound, independent of the elapsed milliseconds.
    function segment(a,b){
     const degrees=Math.abs(b[1]-a[1])+Math.abs(b[2]-a[2])+Math.abs(b[3]-a[3]);
     const count=Math.min(128,Math.max(1,Math.ceil(degrees/20)));
     let left=pose(a);
     for(let i=1;i<=count;i++){
      const right=pose(i===count?b:a.map((x,j)=>x+(b[j]-x)*i/count));
      reserve(left,right);left=right
     }
    }
    if(parked)reserve(pose(initial));
    else if(track.compliant){
     const pressed=initial.slice();pressed[5]=-1.6;segment(initial,pressed)
    }else{
     let previous=initial;
     for(const key of keys){segment(previous,key);previous=key}
     if(spec.motion.cycles>1)segment(previous,keys[0]);
     segment(previous,initial)
    }
   }
  }
 }else{
  // Use local transforms only. The scene may already be rotated or selected.
  function collect(n,parent,top=false){
   if(n.userData.ignoreClearance)return;
   const m=top?parent:parent.clone().multiply(new M().compose(n.position,n.quaternion,n.scale));
   if(n.isMesh){
    const g=n.geometry;
    if(!g.boundingBox)g.computeBoundingBox();
    const s={geometry:g,box:g.boundingBox};
    const a=snapshot(s,m);
    if(!parked&&spec?.use==='water')reserve(a,snapshot(s,new M().makeScale(1,1.045,1).multiply(m)));
    else reserve(a)
   }
   for(const child of n.children)collect(child,m)
  }
  if(!item&&part.node.userData.components){
   // Rendering batches by material. Retain individual solids for the
   // gaps below a desk and between the sofa and coffee table.
   for(const {s,local} of part.node.userData.components)reserve(snapshot(s,root.clone().multiply(local)))
  }else collect(item||part.node,root,true)
 }
 return {spans,box}
}
export function rememberComponents(group){
 const components=[];
 group.updateWorldMatrix(true,true);
 const inv=group.matrixWorld.clone().invert();
 group.traverse(o=>{
  if(!o.isMesh||o.userData.ignoreClearance)return;
  if(!o.geometry.boundingBox)o.geometry.computeBoundingBox();
  components.push({s:{geometry:o.geometry,box:o.geometry.boundingBox,mat:o.userData.walkable},
                   local:inv.clone().multiply(o.matrixWorld)})
 });
 group.userData.components=components
}
export function space(part,[x,z,turn],parked=false){
 let angles=cache.get(part);
 if(!angles){angles=new Map();cache.set(part,angles)}
 const yaw=part.base+turn*Math.PI/2,key=parked&&(part.item?.surfaces||part.spec?.use==='water')?'rest'+yaw:yaw;
 if(!angles.has(key))angles.set(key,build(part,yaw,parked));
 const {spans,box}=angles.get(key),offset=new V(x,0,z);
 return {spans,offset,box:box.clone().translate(offset)}
}
function moved(span,delta){
 const shift=p=>({...p,m:p.m.clone().setPosition(new V().setFromMatrixPosition(p.m).add(delta))});
 return {...span,from:shift(span.from),to:shift(span.to),box:span.box.clone().translate(delta)}
}
export function conflict(a,b){
 if(!a.box.intersectsBox(b.box))return false;
 if(a.spans.length>b.spans.length)return conflict(b,a);
 const delta=a.offset.clone().sub(b.offset),bounds=new T.Box3();
 for(const left of a.spans){
  bounds.copy(left.box).translate(delta);
  let translated;
  for(const right of b.spans){
   if(!bounds.intersectsBox(right.box))continue;
   translated??=moved(left,delta);
   if(!separated(translated,right,-1e-6))return true
  }
 }
 return false
}
