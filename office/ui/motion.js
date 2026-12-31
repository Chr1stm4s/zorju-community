// Interpolate local keyframes. Nothing from the model is evaluated as code.
import * as T from './three.module.js';
const V=T.Vector3,rad=Math.PI/180,clamp=T.MathUtils.clamp;
const down=new V(0,-1,0);
const smooth=x=>{x=clamp(x,0,1);return x*x*(3-2*x)};
const mix=(a,b,s)=>a+(b-a)*s;
const neutral={left:[-28,-34,-30],right:[28,-34,-30],look:[0,0],body:[0,0,0],lift:0,spin:0,glow:0,hue:36};
const period=clip=>clip.frames.reduce((n,f)=>n+f.ms,0);
export const duration=clip=>period(clip)*clip.cycles/1000+1.2;
export function sample(clip,time){
 const frames=clip.frames,ms=Math.max(0,(time-.5)*1000),length=period(clip);
 let local=ms%length,from=ms<length?neutral:frames.at(-1),to,index=0;
 if(ms>=length*clip.cycles){
  local=ms-length*clip.cycles;from=frames.at(-1);to={...neutral,ms:700};index=frames.length
 }else{
  for(to of frames){
   if(local<to.ms)break;
   local-=to.ms;from=to;index++
  }
 }
 const u=smooth(local/to.ms),out={index,weight:Math.min(smooth((time-.5)/.55),smooth((duration(clip)-time)/.7))};
 for(const k of ['left','right','body','look'])out[k]=from[k].map((v,j)=>mix(v,to[k][j],u));
 for(const k of ['spin','lift','glow'])out[k]=mix(from[k],to[k],u);
 out.hue=mix(from.hue??36,to.hue??36,u);
 return out
}
export function resetJoint(item){
 const joint=item?.joint;if(!joint)return;
 joint.rotation.set(0,0,0);joint.position.copy(joint.userData.origin);
 joint.material.emissiveIntensity=0
}
// Two links per arm. Solve the elbow triangle in body space with an outward bend pole.
function reach(arm,point,side,w){
 const elbow=arm.userData.elbow;
 const dir=point.clone().sub(arm.position),length=clamp(dir.length(),.16,.549);
 dir.normalize();
 const pole=new V(side*.55,-1,-.45);
 pole.addScaledVector(dir,-pole.dot(dir)).normalize();
 const along=(.29**2-.26**2+length**2)/(2*length);
 const upper=dir.clone().multiplyScalar(along).addScaledVector(pole,Math.sqrt(Math.max(0,.29**2-along**2)));
 const lower=dir.multiplyScalar(length).sub(upper).normalize();
 const q=new T.Quaternion().setFromUnitVectors(down,upper.normalize());
 arm.quaternion.slerp(q,w);
 lower.applyQuaternion(q.invert());
 elbow.quaternion.identity().slerp(new T.Quaternion().setFromUnitVectors(down,lower),w)
}
export function relax(a){
 a.body.rotation.set(0,0,0);a.head.rotation.z=0;
 a.arms.forEach(arm=>{arm.rotation.set(0,0,0);arm.userData.elbow.quaternion.identity()});
 a.legs.forEach(leg=>{leg.rotation.set(0,0,0);leg.userData.knee.rotation.set(0,0,0)})
}
export function perform(a,item,clip,time){
 const pose=sample(clip,time),w=pose.weight,sit=clip.support==='seat';
 const joint=item.joint;
 if(joint){
  joint.rotation[clip.axis]=pose.spin*rad;
  joint.position.y=joint.userData.origin.y+pose.lift*.01;
  joint.material.emissive.setHSL(pose.hue/360,.9,.52);
  joint.material.emissiveIntensity=pose.glow*.009
 }
 const knee=sit?0:clamp(pose.body[2],0,75)*rad*w;
 const lean=clamp(pose.body[0],-16,22)*rad*w;
 a.body.position.y=(sit?.78:.902)-.75*(1-Math.cos(knee/2));
 a.body.rotation.set(lean,clamp(pose.body[1],-36,36)*rad*w,0);
 a.head.rotation.set(clamp(pose.look[0],-26,40)*rad*w-lean*.55,clamp(pose.look[1],-52,52)*rad*w,0);
 // Counter-rotate the legs so torso turns don't drag the feet along the floor.
 const inverse=a.body.quaternion.clone().invert();
 for(const leg of a.legs){
  leg.rotation.set(sit?-1.52:-knee/2,0,0);
  leg.quaternion.premultiply(inverse);
  leg.userData.knee.rotation.x=sit?1.58:knee
 }
 const anchor=new V(0,.21,.49);
 if(joint){
  const shoulder=a.body.localToWorld(new V(0,.5,0));
  const box=joint.geometry.boundingBox;
  const contact=box.clampPoint(joint.worldToLocal(shoulder),new V());
  a.body.worldToLocal(joint.localToWorld(contact));
  anchor.set(clamp(contact.x,-.24,.24),clamp(contact.y,-.05,.79),clamp(contact.z,.27,.62))
 }
 for(const [j,key] of ['left','right'].entries()){
  const side=j?1:-1,offset=pose[key];
  const target=anchor.clone().add(new V(...offset).multiplyScalar(.01));
  target.x=side*clamp(side*target.x,.094,.8);
  target.z=clamp(target.z,.08,.82);
  reach(a.arms[j],target,side,w)
 }
 return pose.index
}
