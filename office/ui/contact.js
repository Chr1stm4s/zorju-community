import * as T from './three.module.js';
const V=T.Vector3;
export const palm=.11;
const clearance=palm+.002;
// Local-space triangle trees survive any rigid animation of a component.
export function tree(vertices){
 const triangles=[];
 for(let i=0;i<vertices.count;i+=3){
  const p=j=>new V().fromBufferAttribute(vertices,i+j);
  const t=new T.Triangle(p(0),p(1),p(2));
  if(t.getArea()>1e-12)triangles.push(t)
 }
 function split(list){
  const box=new T.Box3();
  for(const t of list)box.expandByPoint(t.a).expandByPoint(t.b).expandByPoint(t.c);
  if(list.length<=12)return {box,list};
  const s=box.getSize(new V()),k=s.x>s.y&&s.x>s.z?'x':s.y>s.z?'y':'z';
  const mid=t=>t.a[k]+t.b[k]+t.c[k];
  list.sort((a,b)=>mid(a)-mid(b));
  const n=list.length>>1;
  return {box,a:split(list.slice(0,n)),b:split(list.slice(n))}
 }
 return split(triangles)
}
export function updateSurfaces(item,body){
 item.updateWorldMatrix(true,true);body.updateWorldMatrix(true,false);
 const inverse=body.matrixWorld.clone().invert();
 for(const s of item.surfaces){
  s.toBody??=new T.Matrix4();s.local??=new T.Matrix4();
  s.toBody.multiplyMatrices(inverse,s.node.matrixWorld);
  s.local.copy(s.toBody).invert()
 }
}
// Rigid transforms are expressed in the employee's body coordinates, including in previews.
export function nearest(s,at,limit=Infinity){
 // Distances require a rigid frame. Bake just the extension of a lift
 // into its distance-query vertices. Triangle collision uses the real matrix.
 if(s.extension){
  const h=s.node.scale.y;
  if(!s.node.visible)return null;
  const toBody=s.toBody.clone().scale(new V(1,1/h,1));
  const local=toBody.clone().invert();
  const box=s.box.clone();box.max.y*=h;
  if(box.distanceToPoint(at.clone().applyMatrix4(local))>limit)return null;
  if(s.metric?.h!==h){
   const vertices=s.vertices.clone();
   for(let i=0;i<vertices.count;i++)vertices.setY(i,vertices.getY(i)*h);
   s.metric={vertices,h,box}
  }
  s=Object.assign(s.metric,{local,toBody})
 }
 const p=at.clone().applyMatrix4(s.local);
 if(s.box.distanceToPoint(p)>limit)return null;
 s.tree??=tree(s.vertices);
 let distance=Infinity,face=null;
 const q=new V(),hit=new V();
 function visit(node){
  if(node.box.distanceToPoint(p)>distance)return;
  if(node.list){
   for(const tri of node.list){
    tri.closestPointToPoint(p,q);
    const d=q.distanceTo(p);
    if(d<distance){distance=d;hit.copy(q);face=tri}
   }
  }else if(node.a.box.distanceToPoint(p)<node.b.box.distanceToPoint(p)){
   visit(node.a);visit(node.b)
  }else{visit(node.b);visit(node.a)}
 }
 visit(s.tree);
 if(!face)return null;
 const normal=face.getNormal(new V()),delta=p.sub(hit);
 const inside=normal.dot(delta)<-1e-7;
 if(distance>1e-7)normal.copy(delta).multiplyScalar((inside?-1:1)/distance);
 return {point:hit.applyMatrix4(s.toBody),normal:normal.transformDirection(s.toBody),
         distance:inside?-distance:distance}
}
export function grip(surfaces,hand,shoulder,side){
 const [id,x,y,pull]=hand,part=surfaces[id];
 if(!part)return new V(side*.35+x*.01,.03+y*.01,.18-pull*.01);
 // Offset the probe tangent to the surface, then project back to the actual moving mesh.
 const probe=shoulder.clone();
 probe.x+=x*.01;probe.y+=y*.01;
 // For a shallow control prefer its operating face over the nearest thin side wall.
 const dims=part.box.getSize(new V());
 if(dims.y<.55*Math.min(dims.x,dims.z)){
  const top=part.box.getCenter(new V());
  top.y=part.box.max.y+.20;
  const local=probe.clone().applyMatrix4(part.local);
  top.x+=T.MathUtils.clamp(local.x-top.x,-dims.x*.32,dims.x*.32);
  top.z+=T.MathUtils.clamp(local.z-top.z,-dims.z*.32,dims.z*.32);
  probe.copy(top.applyMatrix4(part.toBody))
 }
 const hit=nearest(part,probe);
 if(!hit)return shoulder.clone().add(new V(0,-.5,0));
 return hit.point.addScaledVector(hit.normal,clearance+Math.max(0,pull)*.01)
}
export function constrain(surfaces,shoulder,goal,other=null){
 const fit=p=>{
  const d=p.sub(shoulder);
  if(d.lengthSq()<1e-9)d.set(0,-1,0);
  return d.clampLength(.16,.549).add(shoulder)
 };
 function solve(p){
  for(let n=0;n<10;n++){
   fit(p);
   let error=0;
   for(const s of surfaces){
    const hit=nearest(s,p,clearance);
    if(hit&&hit.distance<clearance){
     const push=clearance-hit.distance;
     error=Math.max(error,push);p.addScaledVector(hit.normal,push)
    }
   }
   if(other&&p.distanceTo(other)<2*clearance){
    const d=p.clone().sub(other);if(!d.lengthSq())d.x=1;
    p.copy(other).add(d.setLength(2*clearance));error=1
   }
   if(error<.0001)return fit(p)
  }
  fit(p);
  return (!other||p.distanceTo(other)>=2*palm)&&
   surfaces.every(s=>(nearest(s,p,palm)?.distance??Infinity)>=palm)?p:null
 }
 // When the requested handle is hidden, lower or retract the hand instead of reaching through.
 const fallback=shoulder.clone().add(new V(Math.sign(shoulder.x)*.09,-.52,0));
 return solve(goal.clone())||solve(goal.clone().lerp(fallback,.5))||solve(fallback.clone())||fallback
}
