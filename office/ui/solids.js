import * as T from './three.module.js';
import {RoundedBoxGeometry} from './RoundedBoxGeometry.js';
import {mergeGeometries} from './BufferGeometryUtils.js';

// Geometry only. No remote resources, shaders or expressions come from a recipe.
const primitives={
 box:new T.BoxGeometry(),round:new RoundedBoxGeometry(1,1,1,2,.125),
 sphere:new T.SphereGeometry(.5,20,12),cylinder:new T.CylinderGeometry(.5,.5,1,24),
 cone:new T.ConeGeometry(.5,1,24),ring:new T.TorusGeometry(.407,.093,8,26)
};
const finish=new T.MeshStandardMaterial({vertexColors:true,roughness:.65});
export function sculpture(parts,limit){
 const segments=parts.map(p=>{
  const original=primitives[p.shape];
  const g=original.index?original.toNonIndexed():original.clone();
  g.scale(...p.size);g.rotateZ(p.tilt*Math.PI/180);g.translate(...p.center);
  const colors=new Float32Array(g.attributes.position.count*3);
  const color=new T.Color(p.color);
  for(let i=0;i<colors.length;i+=3)color.toArray(colors,i);
  g.setAttribute('color',new T.BufferAttribute(colors,3));return g
 });
 const g=mergeGeometries(segments,false);
 segments.forEach(s=>s.dispose());
 g.center();g.computeBoundingBox();
 const size=g.boundingBox.getSize(new T.Vector3());
 const scale=limit/Math.max(size.x,size.y,size.z);
 g.scale(scale,scale,scale);size.multiplyScalar(scale);
 g.translate(0,size.y/2,0);
 g.userData.merged=true;
 const mesh=new T.Mesh(g,finish);
 mesh.castShadow=mesh.receiveShadow=true;
 mesh.userData.keep=true;mesh.userData.size=size;
 return mesh
}
// Keep stationary geometry batched. Moving components each have an independent
// pivot, and the contact solver uses the exact same triangles as the renderer.
export const seated=spec=>spec.use==='sit'||(spec.use==='motion'&&spec.motion?.support==='seat');
function articulated(spec,limit){
 const root=new T.Group(),bounds=new T.Box3(),fixed=[];
 const clip=spec.motion,tracks=clip.tracks||[{part:clip.part,pivot:[0,0,0]}];
 const byId=new Map(tracks.map(track=>[track.part,track]));
 root.surfaces=[];root.joints=new Map();root.userData.keep=true;
 const segments=spec.parts.map(p=>{
  const src=primitives[p.shape];
  const g=src.index?src.toNonIndexed():src.clone();
  g.scale(...p.size);g.rotateZ(p.tilt*Math.PI/180);g.translate(...p.center);
  g.computeBoundingBox();bounds.union(g.boundingBox);
  return g
 });
 const size=bounds.getSize(new T.Vector3()),center=bounds.getCenter(new T.Vector3());
 const factor=limit/Math.max(size.x,size.y,size.z),scale=new T.Vector3().setScalar(factor);
 const width={small:1,medium:1.28,large:1.7}[spec.size]||1.28;
 if(seated(spec))scale.set(width*.9/size.x,.54/size.y,.9/size.z);
 else if(clip.tracks){
  // Fit tall controls to the rig's usable reach. Preserve the base footprint.
  const touched=new Set(clip.frames.flatMap(f=>[f.left[0],f.right[0]]).filter(i=>i>=0));
  const tops=Array.from(touched,id=>segments[id].boundingBox.max.y-bounds.min.y);
  if(tops.length)scale.y=Math.min(scale.y,1.2/Math.max(...tops))
 }
 size.multiply(scale);root.userData.size=size;
 function attach(g,paint){
  const m=new T.Mesh(g,paint);m.castShadow=m.receiveShadow=true;
  m.userData.keep=g.userData.merged=true;root.add(m);return m
 }
 segments.forEach((g,id)=>{
  const part=spec.parts[id],track=byId.get(id);
  g.translate(-center.x,-bounds.min.y,-center.z);g.scale(...scale.toArray());
  g.computeBoundingBox();
  const color=new T.Color(part.color),colors=new Float32Array(g.attributes.position.count*3);
  for(let k=0;k<colors.length;k+=3)color.toArray(colors,k);
  g.setAttribute('color',new T.BufferAttribute(colors,3));
  let node=root;
  if(track){
   const pivot=g.boundingBox.getSize(new T.Vector3()).multiply(new T.Vector3(...track.pivot)).multiplyScalar(.005);
   pivot.add(g.boundingBox.getCenter(new T.Vector3()));
   if(track.axisCenter){
    pivot.x=(track.axisCenter[0]-center.x)*scale.x;
    pivot.z=(track.axisCenter[1]-center.z)*scale.z
   }
   g.translate(-pivot.x,-pivot.y,-pivot.z);
   const material=finish.clone();material.userData.roomOnly=true;
   material.emissive.set(0xffba59);material.emissiveIntensity=0;
   node=attach(g,material);node.position.copy(pivot);node.userData.origin=pivot;
   root.joints.set(id,node)
  }else fixed.push(g);
  const circular=['sphere','cylinder','cone'].includes(part.shape)&&part.tilt===0&&part.size[0]===part.size[2];
  root.surfaces.push({node,vertices:g.attributes.position,box:g.boundingBox.clone(),circular,ringSegments:part.shape==='ring'?primitives.ring.parameters.tubularSegments:0})
 });
 // The automatic lift spans the gap between stacked levels. Its full
 // rendered cylinder participates in the same mesh and sweep queries.
 const lift=clip.mechanism?.groups?.at(-1);
 if(lift?.lift>0){
  const driven=lift.parts.map(i=>root.joints.get(i));
  const driver=driven[0],origin=driver.userData.origin.clone();
  origin.y=Math.min(...driven.map(n=>n.userData.origin.y+n.geometry.boundingBox.min.y));
  const g=new T.CylinderGeometry(.033,.033,1,16).toNonIndexed();
  g.translate(0,.5,0);g.computeBoundingBox();
  const paint=new T.MeshStandardMaterial({color:0xd99a43,metalness:.28,roughness:.36});
  paint.userData.roomOnly=true;
  const rod=attach(g,paint);
  rod.userData.origin=origin;rod.position.copy(origin);
  rod.scale.y=.0000001;rod.visible=false;
  root.lift={rod,driver};
  root.joints.set(root.surfaces.length,rod);
  root.surfaces.push({node:rod,vertices:g.attributes.position,box:g.boundingBox.clone(),extension:true})
 }
 if(fixed.length){
  attach(mergeGeometries(fixed,false),finish);
  fixed.forEach(g=>g.dispose())
 }
 if(seated(spec)){
  const pad=sculpture([{shape:'round',color:spec.parts.at(-1).color,size:[width,.164,1],tilt:0,center:[0,0,0]}],width);
  pad.position.y=.54;root.add(pad);size.set(width,.704,1);
  pad.geometry.computeBoundingBox();
  root.surfaces.push({node:pad,vertices:pad.geometry.attributes.position,box:pad.geometry.boundingBox.clone()})
 }
 return root
}
// Scale any generated stool base to the rig's hip height and add a usable padded top.
export function furnishing(spec,preview=false){
 if(spec.use==='motion'&&spec.motion){
  const root=articulated(spec,{small:.82,medium:1.56,large:2.5}[spec.size]);
  if(preview){
   const size=root.userData.size,s=2.12/Math.max(size.x,size.y,size.z);
   root.scale.setScalar(s);size.multiplyScalar(s)
  }
  return root
 }
 const seat=seated(spec);
 const mesh=sculpture(spec.parts,seat?1.1:preview?2.12:{small:.82,medium:1.56,large:2.5}[spec.size]);
 if(!seat)return mesh;
 const size=mesh.userData.size;
 const width={small:1,medium:1.28,large:1.7}[spec.size]||1.28;
 mesh.geometry.scale(width*.9/size.x,.54/size.y,.9/size.z);
 const pad=sculpture([{shape:'round',color:spec.parts.at(-1).color,size:[width,.164,1],tilt:0,center:[0,0,0]}],width);
 pad.position.y=.54;mesh.add(pad);
 size.set(width,.704,1);
 if(preview){mesh.scale.setScalar(2.12/width);size.multiplyScalar(2.12/width)}
 return mesh
}
let renderer,stage,cam,pivot,work,drag,frame,previous;
function draw(ms){
 if(!$('maker').open||!work){frame=null;return}
 frame=requestAnimationFrame(draw);
 if(ms-previous<40)return;
 if(work.userData.play)work.userData.play(ms/1000);
 else if(!drag&&ms>pivot.userData.rest)pivot.rotation.y+=.009;
 previous=ms;renderer.render(stage,cam)
}
const $=id=>document.getElementById(id);
export function showObject(parts,desk=null,spec=null){
 const canvas=$('turntable');
 if(work){
  work.removeFromParent();
  work.traverse(o=>{if(o.geometry?.userData.merged)o.geometry.dispose();if(o.material?.userData.roomOnly&&!o.material.map)o.material.dispose()});
  const screen=work.userData.screen;if(screen){screen.map.dispose();screen.dispose()}
  work=null
 }
 canvas.hidden=!parts&&!desk;$('emptyObject').hidden=!!parts||!!desk;
 if(!parts&&!desk)return;
 if(!renderer){
  renderer=new T.WebGLRenderer({canvas,alpha:true,antialias:true,powerPreference:'low-power'});
  renderer.setSize(560,490,false);
  stage=new T.Scene();stage.add(new T.HemisphereLight(0xfff4df,0xffebdf,1.8));
  const key=new T.DirectionalLight(0xfffaf1,2.35);key.position.set(-4,6,4);stage.add(key);
  cam=new T.OrthographicCamera(-1.74,1.74,1.52,-1.52,.1,30);cam.position.set(0,2.55,7);cam.lookAt(0,.8,0);
  pivot=new T.Group();stage.add(pivot);
  canvas.onpointerdown=e=>{drag={x:e.clientX,r:pivot.rotation.y};canvas.setPointerCapture(e.pointerId)};
  canvas.onpointermove=e=>{if(drag)pivot.rotation.y=drag.r+(e.clientX-drag.x)*.018};
  canvas.onlostpointercapture=()=>{drag=null;pivot.userData.rest=performance.now()+3500}
 }
 work=desk||(spec?furnishing(spec,true):sculpture(parts,2.12));
 pivot.add(work);pivot.rotation.y=work.userData.play?.38:-.48;pivot.userData.rest=performance.now()+1800;
 cam.position.set(0,work.userData.size.y*.47+2.1,7);cam.lookAt(0,work.userData.size.y*.47,0);
 if(!frame){previous=0;frame=requestAnimationFrame(draw)}
}
