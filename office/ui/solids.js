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
let renderer,stage,cam,pivot,work,drag,frame,previous;
function draw(ms){
 if(!$('maker').open||!work){frame=null;return}
 frame=requestAnimationFrame(draw);
 if(ms-previous<40)return;
 if(!drag&&ms>pivot.userData.rest)pivot.rotation.y+=.009;
 previous=ms;renderer.render(stage,cam)
}
const $=id=>document.getElementById(id);
export function showObject(parts,desk=null){
 const canvas=$('turntable');
 if(work){
  work.removeFromParent();
  work.traverse(o=>{if(o.geometry?.userData.merged)o.geometry.dispose()});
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
 work=desk||sculpture(parts,2.12);
 pivot.add(work);pivot.rotation.y=-.48;pivot.userData.rest=performance.now()+1800;
 cam.position.set(0,work.userData.size.y*.47+2.1,7);cam.lookAt(0,work.userData.size.y*.47,0);
 if(!frame){previous=0;frame=requestAnimationFrame(draw)}
}
