import {seated} from './solids.js';
import * as T from './three.module.js';
const $=id=>document.getElementById(id);
const bounds={desk:[1.32,1.18,.1],sofa:[1.79,1.65,.85],plant:[.43,.43,0],souvenir:[.46,.46,0]};
const titles={left:'ต้นไม้ซ้าย',right:'ต้นไม้ขวา',sofa:'โซฟาและโต๊ะกลาง',cat:'แมวนำโชค',globe:'ลูกโลก',cup:'ถ้วยรางวัล'};
const ray=new T.Raycaster(),plane=new T.Plane(new T.Vector3(0,1,0),0);
const ring=new T.Mesh(new T.RingGeometry(.95,1,64),new T.MeshBasicMaterial({color:0xffe478,side:T.DoubleSide,depthTest:false,transparent:true,opacity:.92}));
ring.rotation.x=-Math.PI/2;ring.renderOrder=9;
const items=new Map();
let w,d,scene,camera,send,reset,current={},draft=null,chosen=null,drag=null,undo=[];
const canvas=$('scene');
export const editing=()=>!!draft;
export const layoutKey=s=>JSON.stringify(s.floorPlan||{});
export function startFloor(width,depth,parent,cam,plan){
 w=width;d=depth;scene=parent;camera=cam;items.clear();current=plan||{};
 if(draft){drag=null;chosen=null;ring.removeFromParent()}
}
function orient(part,[x,z,turn]){
 const r=part.base+turn*Math.PI/2;
 part.position=[x,z,turn];part.node.position.set(x,0,z);part.node.rotation.y=r;
 if(part.seat)Object.assign(part.seat,{x:x-.44*Math.sin(r),z:z-.44*Math.cos(r),cx:x,cz:z,r});
}
export function addPiece(id,kind,node,x,z,r,seat=null,name='',extent=bounds[kind]){
 const part={id,node,kind,extent,base:r,seat,title:name||titles[id],origin:[x,z,0]};
 items.set(id,part);
 orient(part,part.origin);return part
}
function footprint(part,[x,z,t]){
 const r=part.base+t*Math.PI/2,[a,b,offset]=part.extent,c=Math.cos(r),s=Math.sin(r);
 return {x:x+offset*s,z:z+offset*c,axes:[[c,-s,a],[s,c,b]]}
}
function overlap(a,b){
 const dx=a.x-b.x,dz=a.z-b.z;
 for(const [x,z] of [...a.axes,...b.axes]){
  const span=p=>p.axes.reduce((total,[u,v,size])=>total+size*Math.abs(u*x+v*z),0);
  if(Math.abs(x*dx+z*dz)>span(a)+span(b)+.06)return false
 }
 return true
}
export function fitsHere(id,size,spec){
 const part=items.get(id);
 if(!part?.node.visible)return true;
 const replacement={...part,extent:clearance(size,spec)};
 return valid(replacement,part.position)
}
function valid(part,point){
 const a=footprint(part,point),[u,v]=a.axes;
 for(const i of [-1,1])for(const j of [-1,1]){
  const x=a.x+i*u[0]*u[2]+j*v[0]*v[2],z=a.z+i*u[1]*u[2]+j*v[1]*v[2];
  if(Math.abs(x)>w-.12||z>d-.13||z< -d+.23+Math.abs(x)*2.92/w)return false;
  if(z>d-2.8&&Math.abs(x)>w-(z-d+2.8)*w*.42/2.8-.16)return false
 }
 for(const [x,z,sx,sz] of [[w-1.4,1.87,1.09,1],[-w+1.7,-d+2.95,1.82,.71],[0,d-.3,2.9,.58]]){
  if(overlap(a,{x,z,axes:[[1,0,sx],[0,1,sz]]}))return false
 }
 for(const b of items.values()){
  if(b.id===part.id||!b.node.visible)continue;
  if(overlap(a,footprint(b,b.position)))return false
 }
 return true
}
export function finishFloor(){
 const plan=draft||current;
 for(const part of items.values()){
  const p=plan[part.id];
  if(part.kind==='souvenir')part.node.visible=false;
  if(p)orient(part,p)
 }
 for(const part of items.values()){
  if(!plan[part.id])continue;
  if(valid(part,part.position))part.node.visible=true;
  else orient(part,part.origin)
 }
 if(draft)list()
}
export function blocked(x,z){
 for(const p of items.values()){
  if(!p.node.visible||p.seat)continue;
  const dx=x-p.position[0],dz=z-p.position[1];
  if(p.kind==='sofa'){
   const s=Math.sin(p.node.rotation.y),c=Math.cos(p.node.rotation.y),a=Math.abs(dx*c-dz*s),b=dx*s+dz*c;
   if((a<1.93&&b>-.94&&b<-.22)||(a<1.23&&b>1.22&&b<2.64))return true
  }else if(p.radius){
   const c=Math.cos(p.node.rotation.y),s=Math.sin(p.node.rotation.y);
   const u=(dx*c-dz*s)/(p.radius.x+.25),v=(dx*s+dz*c)/(p.radius.z+.25);
   if(u*u+v*v<1)return true
  }else if(dx*dx+dz*dz<(Math.max(...p.extent)+.25)**2)return true
 }
 return false
}
export function couch(){
 const part=items.get('sofa'),r=part.node.rotation.y;
 return {x:part.position[0]+.36*Math.sin(r),z:part.position[1]+.36*Math.cos(r),r}
}
// Keep the front clear even for wide objects rotated against a wall.
export function clearance(size,spec){
 if(!spec.designer&&!spec.clearance&&!seated(spec))return [Math.max(.25,size.x/2),Math.max(.25,size.z/2),0];
 const half={small:.5,medium:.64,large:.85}[spec.size];
 return [Math.max(half,size.x/2),Math.max(.5,size.z/2),0]
}
export function approach(p,angle=0){
 const r=p.node.rotation.y+angle,s=Math.sin(r),c=Math.cos(r);
 const offset=p.radius?standOff(p.radius,angle):Math.max(...p.extent)+.43;
 return {x:p.position[0]+s*offset,z:p.position[1]+c*offset,r:r+Math.PI}
}
export function stations(){
 return Array.from(items.values()).filter(p=>p.node.visible&&p.spec)
}
export function motionRadius(spec,size){
 return spec.use==='motion'&&!seated(spec)?{x:Math.max(.16,size.x/2),z:Math.max(.16,size.z/2),offset:spec.motion?.review?.offset||0}:null
}
export function standOff(radius,angle){
 return Math.hypot(radius.x*Math.sin(angle),radius.z*Math.cos(angle))+.33+(radius.offset||0)
}
// Score approach directions against every requested grip in object coordinates.
export function accessAngles(item,spec,rotation=0){
 if(seated(spec))return [0];
 if(spec.use==='motion'&&spec.motion.review)return [spec.motion.review.angle];
 if(!item.surfaces)return rotation===0?[1.12,-1.12,0]:[0,.8,-.8];
 const radius=motionRadius(spec,item.userData.size),targets=[];
 for(const [j,key] of ['left','right'].entries()){
  const ids=new Set(spec.motion.frames.map(f=>spec.motion.tracks?f[key][0]:spec.motion.part));
  for(const id of ids){
   const surface=item.surfaces[id];if(!surface)continue;
   const c=surface.box.getCenter(new T.Vector3());
   if(surface.node!==item)c.add(surface.node.userData.origin);
   targets.push([c.x,c.z,j?.317:-.317])
  }
 }
 const cost=angle=>{
  const s=Math.sin(angle),c=Math.cos(angle),gap=standOff(radius,angle);
  let score=.07*Math.cos(angle+rotation)**2+.025*Math.cos(angle+rotation);
  for(const [x,z,side] of targets)score+=Math.hypot(gap-x*s-z*c,x*c-z*s+side);
  return score
 };
 return Array.from({length:16},(_,i)=>i*Math.PI/8).sort((a,b)=>cost(a)-cost(b))
}
export function planSpot(spec,size,canReach,occupied,object){
 const facing=Array.from({length:4},(_,k)=>accessAngles(object,spec,k*Math.PI/2)[0]);
 const part={id:'proposal',base:0,node:new T.Group(),radius:motionRadius(spec,size),extent:clearance(size,spec)};
 const desk=Array.from(items.values()).find(p=>p.seat&&p.title==='โต๊ะ '+spec.designer);
 const target={window:[-w*.6,-d+4],lounge:items.get('sofa').position,desk:desk?.position,entry:[0,d-2]}[spec.zone]||[0,0];
 const candidates=[];
 for(let j=0;j<650;j++){
  const r=.54*Math.sqrt(j),x=Math.round((target[0]+r*Math.cos(j*2.4))*10)/10,z=Math.round((target[1]+r*Math.sin(j*2.4))*10)/10;
  if(Math.abs(x)>w||Math.abs(z)>d||Math.abs(x)<1.1&&z>0)continue;
  if(occupied.some(p=>Math.hypot(p.x-x,p.z-z)<Math.max(...part.extent)+.62))continue;
  for(let k=0;k<4;k++){
   const turn=[0,1,3,2][k],point=[x,z,turn];
   if(!valid(part,point))continue;
   orient(part,point);
   const front=approach(part,facing[turn]);
   candidates.push({point,front,cost:r+.46*k+.17*Math.hypot(front.x,front.z)})
  }
  if(candidates.length>=90)break
 }
 const others=stations().map(p=>approach(p,accessAngles(p.item,p.spec,p.node.rotation.y)[0]));
 items.set(part.id,part);
 try{
  for(const {point,front} of candidates.sort((a,b)=>a.cost-b.cost)){
   orient(part,point);
   if(canReach(front,others))return point
  }
 }finally{items.delete(part.id)}
 return null
}
function hint(text){$('floorHint').textContent=text}
function select(part){
 chosen=part;ring.removeFromParent();
 $('piece').value=part?.id||'';
 $('rotatePiece').disabled=!part;
 $('removePiece').disabled=part?.kind!=='souvenir';
 if(!part)return;
 ring.scale.set(part.extent[0]*1.17,part.extent[1]*1.24,1);
 ring.position.set(0,.088,part.extent[2]);part.node.add(ring);
 hint(part.title+' · ลากไปวาง หรือขยับด้วยปุ่มลูกศร')
}
function list(){
 $('piece').replaceChildren(new Option('เลือกของในห้อง',''));
 for(const item of items.values())if(item.node.visible)$('piece').add(new Option(item.title,item.id));
 const shelf=$('customPiece');
 shelf.replaceChildren(new Option('＋ ผลงาน AI',''));
 for(const item of items.values())if(item.id.startsWith('art')&&!item.node.visible)shelf.add(new Option(item.title,item.id));
 shelf.hidden=shelf.options.length<2;
 for(const b of document.querySelectorAll('[data-souvenir]'))b.disabled=!!draft?.[b.dataset.souvenir];
 $('undoFloor').disabled=!undo.length;select(chosen?.node.visible?chosen:null)
}
function point(e){
 const rect=canvas.getBoundingClientRect();
 ray.setFromCamera({x:(e.clientX-rect.left)*2/rect.width-1,y:1-(e.clientY-rect.top)*2/rect.height},camera);
 return ray.ray.intersectPlane(plane,new T.Vector3())
}
function snapshot(){undo.push({...draft});if(undo.length>40)undo.shift();$('undoFloor').disabled=false}
function move(x,z,t,remember=true){
 if(!chosen)return false;
 const next=[Math.round(x*10)/10,Math.round(z*10)/10,t];
 if(!valid(chosen,next)){hint('ตรงนี้วางไม่ได้ ลองขยับให้ห่างจากผนังและของชิ้นอื่น');return false}
 if(remember)snapshot();
 orient(chosen,next);draft[chosen.id]=next;hint('วาง '+chosen.title+' แล้ว');return true
}
function restore(plan){
 draft=plan;hint('เรียกผังเดิมกลับมาแล้ว');
 for(const part of items.values()){
  orient(part,plan[part.id]||part.origin);
  part.node.visible=part.kind!=='souvenir'||!!plan[part.id]
 }
 list()
}
export function add(id){
 const item=items.get(id);
 for(let j=0;j<500;j++){
  const a=j*2.4,r=.32*Math.sqrt(j);
  const p=[Math.round(10*r*Math.sin(a))/10,Math.round(10*(1+r*Math.cos(a)))/10,0];
  if(valid(item,p)){
   snapshot();draft[id]=p;orient(item,p);item.node.visible=true;
   select(item);list();return true
  }
 }
 hint('ยังไม่มีพื้นที่ว่างสำหรับของชิ้นนี้')
}
function finish(){
 draft=drag=null;select(null);document.body.classList.remove('arranging');$('floorTools').hidden=true;
 reset();$('prefs').showModal()
}
export function layoutSaved(ok){
 $('saveFloor').disabled=false;
 if(ok)finish();else hint('บันทึกไม่สำเร็จ ลองคืนตำแหน่งเดิม')
}
export function initFloor(post,rebuild){
 send=post;reset=rebuild;
 $('arrange').onclick=()=>{
  $('prefs').close();draft={...current};undo=[];
  document.body.classList.add('arranging');$('floorTools').hidden=false;
  hint('ลากโต๊ะ โซฟา หรือต้นไม้ไปวาง เลือกของสะสมเพิ่มได้');list()
 };
 $('customPiece').onchange=e=>{if(e.target.value)add(e.target.value)};
 $('piece').onchange=e=>select(items.get(e.target.value));
 $('cancelFloor').onclick=finish;
 $('saveFloor').onclick=()=>{
  $('saveFloor').disabled=true;send('layoutSave',{data:draft})
 };
 $('undoFloor').onclick=()=>{if(undo.length)restore(undo.pop())};
 $('defaultFloor').onclick=()=>{snapshot();restore({});hint('คืนผังเริ่มต้นแล้ว กดย้อนกลับได้')};
 $('rotatePiece').onclick=()=>{if(chosen){const [x,z,t]=chosen.position;move(x,z,(t+1)%4)}};
 $('removePiece').onclick=()=>{if(chosen?.kind==='souvenir'){
  snapshot();delete draft[chosen.id];chosen.node.visible=false;list();hint('เก็บของสะสมแล้ว')
 }};
 for(const b of document.querySelectorAll('[data-souvenir]'))b.onclick=()=>add(b.dataset.souvenir);
 canvas.onpointerdown=e=>{
  if(!draft||e.button!==0||drag)return;
  const start=point(e);
  const candidates=[...items.values()].filter(x=>x.node.visible);
  const hit=ray.intersectObjects(candidates.map(p=>p.node),true).find(h=>h.object!==ring);
  if(!hit)return;
  let node=hit.object;
  while(node.parent&&node.parent!==scene)node=node.parent;
  const part=candidates.find(x=>x.node===node);
  if(!part)return;
  select(part);canvas.setPointerCapture(e.pointerId);
  drag={id:e.pointerId,start,from:part.position,moved:false}
 };
 canvas.onpointermove=e=>{
  if(!drag||drag.id!==e.pointerId)return;
  const p=point(e).sub(drag.start);
  if(!drag.moved&&p.length()<.1)return;
  if(move(drag.from[0]+p.x,drag.from[1]+p.z,drag.from[2],!drag.moved))drag.moved=true
 };
 canvas.onlostpointercapture=canvas.onpointerup=canvas.onpointercancel=()=>{drag=null};
 window.addEventListener('keydown',e=>{
  if(!draft||$('saveFloor').disabled)return;
  if(e.key==='Escape'){finish();return}
  if(!chosen||e.target.tagName==='SELECT')return;
  const dir={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];
  if(!dir)return;
  e.preventDefault();const [x,z,t]=chosen.position;move(x+dir[0]*.2,z+dir[1]*.2,t)
 })
}
