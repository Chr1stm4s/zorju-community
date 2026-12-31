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
export function sculpture(parts,limit,part=-1){
 const segments=parts.map(p=>{
  const original=primitives[p.shape];
  const g=original.index?original.toNonIndexed():original.clone();
  g.scale(...p.size);g.rotateZ(p.tilt*Math.PI/180);g.translate(...p.center);
  const colors=new Float32Array(g.attributes.position.count*3);
  const color=new T.Color(p.color);
  for(let i=0;i<colors.length;i+=3)color.toArray(colors,i);
  g.setAttribute('color',new T.BufferAttribute(colors,3));return g
 });
 const span=segments[part]?.attributes.position.count;
 const start=span?segments.slice(0,part).reduce((n,g)=>n+g.attributes.position.count,0):0;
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
 if(span){
  // Split only the selected solid, keeping its exact position in the normalized mesh.
  const moving=new T.BufferGeometry();
  for(const [key,attr] of Object.entries(g.attributes)){
   const a=attr.array,n=attr.itemSize,lo=start*n,hi=(start+span)*n;
   moving.setAttribute(key,new T.BufferAttribute(a.slice(lo,hi),n));
   const fixed=new Float32Array(a.length-(hi-lo));fixed.set(a.subarray(0,lo));fixed.set(a.subarray(hi),lo);
   g.setAttribute(key,new T.BufferAttribute(fixed,n))
  }
  g.computeBoundingBox();g.computeBoundingSphere();
  moving.computeBoundingBox();moving.userData.merged=true;
  const joint=new T.Mesh(moving,finish.clone());
  joint.material.userData.roomOnly=true;
  joint.material.emissive.set(0xffba59);
  joint.material.emissiveIntensity=0;
  joint.castShadow=joint.receiveShadow=true;
  moving.boundingBox.getCenter(joint.position);moving.center();
  joint.userData.origin=joint.position.clone();
  mesh.add(joint);mesh.joint=joint
 }
 return mesh
}
export const seated=spec=>spec.use==='sit'||(spec.use==='motion'&&spec.motion?.support==='seat');
// Scale any generated stool base to the rig's hip height and add a usable padded top.
export function furnishing(spec,preview=false){
 const seat=seated(spec);
 const mesh=sculpture(spec.parts,seat?1.1:preview?2.12:{small:.82,medium:1.56,large:2.5}[spec.size],spec.use==='motion'&&!seat?spec.motion?.part:-1);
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
