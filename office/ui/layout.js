import {space,conflict} from './room-space.js';
import {seated} from './solids.js';
import * as T from './three.module.js';
const $=id=>document.getElementById(id);
const bounds={desk:[1.32,1.18,.1],sofa:[1.79,1.65,.85],plant:[.43,.43,0],souvenir:[.46,.46,0]};
const titles={left:'ต้นไม้ซ้าย',right:'ต้นไม้ขวา',sofa:'โซฟาและโต๊ะกลาง',cat:'แมวนำโชค',globe:'ลูกโลก',cup:'ถ้วยรางวัล'};
const ray=new T.Raycaster(),plane=new T.Plane(new T.Vector3(0,1,0),0);
const ring=new T.Mesh(new T.RingGeometry(.95,1,64),new T.MeshBasicMaterial({color:0xffe478,side:T.DoubleSide,depthTest:false,transparent:true,opacity:.92}));
ring.rotation.x=-Math.PI/2;ring.renderOrder=9;ring.userData.ignoreClearance=true;
const items=new Map();
let w,d,scene,camera,send,reset,current={},draft=null,chosen=null,drag=null,undo=[];
const canvas=$('scene');
export const editing=()=>!!draft;
export const layoutKey=s=>JSON.stringify(s.floorPlan||{});
export function startFloor(width,depth,parent,cam,plan){
 w=width;d=depth;scene=parent;camera=cam;items.clear();fixtures.length=0;current=plan||{};jams=[];pending=null;
 if(draft){drag=null;chosen=null;ring.removeFromParent()}
}
function orient(part,[x,z,turn]){
 const r=part.base+turn*Math.PI/2;
 part.position=[x,z,turn];part.node.position.set(x,0,z);part.node.rotation.y=r;
 if(part.seat)Object.assign(part.seat,{x:x-.76*Math.sin(r),z:z-.76*Math.cos(r),cx:x,cz:z,r});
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
export function fitsHere(id,size,spec,item){
 const part=items.get(id);
 if(!part?.node.visible)return true;
 const replacement={...part,item,spec,extent:clearance(size,spec),radius:motionRadius(spec,size)};
 if(valid(replacement,part.position))return true;
 if(draft||!current[id]||!$('autoDecor')?.checked)return false;
 // A different stroke may require a new spot. Try the replacement without
 // touching the real piece. Once saved, the new scene is checked again.
 replacement.node=new T.Group();
 items.set(id,replacement);
 try{return repairs(current).length>0}
 finally{items.set(id,part)}
}
function fitsFloor(part,point){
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
let reachable,needsRepair=false,rejected=null;
// Fixtures are registered before batching removes their individual meshes.
const fixtures=[];
export function fixture(node){
 fixtures.push(space({node,base:node.rotation.y},[node.position.x,node.position.z,0]))
}
function withinRoom(volume){
 const {min,max}=volume.box;
 for(const x of [min.x,max.x])for(const z of [min.z,max.z]){
  if(!Number.isFinite(x+z)||Math.abs(x)>w-.02||z>d-.02||z< -d+.04+Math.abs(x)*2.92/w)return false;
  if(z>d-2.8&&Math.abs(x)>w-(z-d+2.8)*w*.42/2.8)return false;
 }
 return !fixtures.some(b=>conflict(volume,b))
}
function valid(part,point,parked=false){
 if(!fitsFloor(part,point))return false;
 const volume=space(part,point,parked);
 if(!withinRoom(volume))return false;
 for(const other of items.values()){
  if(other.id===part.id||!other.node.visible)continue;
  if(conflict(volume,space(other,other.position,parked)))return false
 }
 return true
}
function placed(plan){
 return [...items.values()].filter(p=>p.kind!=='souvenir'||plan[p.id])
}
function unsafe(plan){
 return placed(plan).filter(p=>plan[p.id]&&(!p.node.visible||p.position.some((v,i)=>v!==plan[p.id][i])||!valid(p,p.position)))
}
export function finishFloor(canReach){
 reachable=canReach;
 const plan=draft||current;
 for(const part of items.values()){
  part.node.visible=part.kind!=='souvenir'||!!plan[part.id];
  orient(part,plan[part.id]||part.origin)
 }
 const affected=unsafe(plan);
 needsRepair=affected.length>0;
 for(const part of affected)part.held=true;
 // Keep the recipe and original coordinates available to the planner. Never
 // display overlapping parked objects, or begin a visit to a held mechanism.
 for(const part of affected){
  if(!valid(part,part.position,true)){
   if(part.kind==='souvenir')part.node.visible=false;
   else orient(part,part.origin)
  }
 }
 for(const part of items.values()){
  if(part.spec&&part.node.visible&&!valid(part,part.position))part.held=needsRepair=true
 }
 if(draft)list()
}
function accessible(aisle=false){
 const fronts=[...items.values()].filter(p=>p.spec&&p.node.visible)
  .map(p=>approach(p,accessAngles(p.item,p.spec,p.node.rotation.y)[0]));
 return reachable(fronts[0],fronts.slice(1),aisle)
}
// Try local rotations and short displacements first. Each alternative is a
// complete plan, including the routes from the door to desks and stations.
function repairs(plan){
 const original=placed(plan).map(p=>[p,p.position,p.node.visible]);
 const options=[];
 function restoreScene(){
  for(const [p,pos,visible] of original){orient(p,pos);p.node.visible=visible}
 }
 try{
  for(let pass=0;pass<6&&options.length<3;pass++){
   const next={...plan};
   for(const [p] of original){
    orient(p,plan[p.id]||p.origin);p.node.visible=true
   }
   const affected=unsafe(plan);
   if(!affected.length)break;
   if(pass%2)affected.reverse();
   affected.sort((a,b)=>Number(!!b.spec)-Number(!!a.spec));
   // Leave unrelated pieces untouched. As soon as a conflict is resolved
   // the other participant can keep its original location.
   const moving=[];
   for(const p of affected){
    if(valid(p,p.position))continue;
    moving.push(p);p.node.visible=false
   }
   let ok=true;
   for(const p of moving){
    const [x,z,t]=plan[p.id];
    let found=false;
    for(let j=0;j<720&&!found;j++){
     const r=.4*Math.sqrt(j),angle=j*2.4+pass*1.17;
     const u=Math.round((x+r*Math.cos(angle))*10)/10,v=Math.round((z+r*Math.sin(angle))*10)/10;
     for(const turn of [0,1,3,2]){
      if(pass>=2&&!j)continue;
      const point=[u,v,(t+turn)%4];
      if(!valid(p,point))continue;
      orient(p,point);p.node.visible=true;
      if(accessible()){next[p.id]=point;found=true;break}
      p.node.visible=false
     }
    }
    if(!found){ok=false;break}
   }
   if(ok&&!unsafe(next).length&&accessible()&&!options.some(o=>JSON.stringify(o)===JSON.stringify(next)))options.push(next)
  }
 }finally{restoreScene()}
 return options
}
// Only record repeated trouble in the live room. A normal turn, a brief
// greeting, or someone sitting down should not rearrange the furniture.
let jams=[],nextChange=0,roomPeople=[],lane;
export function observeWalk(a,action,goal,t,dt,people,canWalk,negotiating){
 roomPeople=people;lane=canWalk;
 if(draft||!$('autoDecor').checked||performance.now()<nextChange)return;
 const {x,z}=a.node.position,dist=Math.hypot(goal.x-x,goal.z-z);
 if(dist<.025)return;
 const dx=(goal.x-x)/dist,dz=(goal.z-z)/dist;
 const blocked=['wait','back','yield','side','other','short'].includes(action);
 const narrow=!canWalk(x+dz*.94,z-dx*.94)&&!canWalk(x-dz*.94,z+dx*.94);
 if(!blocked&&!narrow)return;
 jams=jams.filter(j=>t-j.last<45);
 let spot=jams.find(j=>Math.hypot(j.x-x,j.z-z)<1.05);
 if(!spot){
  spot={x,z,dx,dz,score:0,visits:new Map()};
  jams.push(spot)
 }
 spot.last=t;
 const previous=spot.visits.get(a)??-Infinity;
 if(narrow&&t-previous>2.5)spot.score+=.72;
 spot.visits.set(a,t);
 if(blocked)spot.score+=dt*(negotiating ? .35 : 1.5);
 if(a.obstruction)spot.part=a.obstruction.id
}
function openness(j){
 let points=0;
 for(const along of [-.48,0,.48]){
  for(let k=-5;k<=5;k++){
   const x=j.x+along*j.dx+k*.23*j.dz,z=j.z+along*j.dz-k*.23*j.dx;
   if(lane(x,z))points++
  }
 }
 return points
}
function freeToMove(p,point,origin=p.position){
 const r=Math.max(...p.extent);
 return !roomPeople.some(a=>a.visit?.part===p||a.node.visible&&
   (Math.hypot(a.node.position.x-point[0],a.node.position.z-point[1])<r+.84||
   p.seat&&Math.hypot(a.node.position.x-origin[0],a.node.position.z-origin[1])<r+.55))
}
function widen(j){
 const options=[],before=openness(j);
 const cost=p=>(p.id===j.part?-5:0)+(p.seat?4:0)+Math.hypot(p.position[0]-j.x,p.position[1]-j.z);
 const nearby=placed(current).filter(p=>p.node.visible&&Math.hypot(p.position[0]-j.x,p.position[1]-j.z)<Math.max(...p.extent)+1.9);
 for(const p of nearby.sort((a,b)=>cost(a)-cost(b))){
  const origin=p.position;
  if(roomPeople.some(a=>a.visit?.part===p))continue;
  try{
   const candidates=[];
   const routes=jams.filter(q=>q!==j&&lane(q.x,q.z));
   const lateral=([x,z])=>Math.abs((x-j.x)*j.dz-(z-j.z)*j.dx);
   for(let n=1;n<=180;n++){
    const r=.32*Math.sqrt(n),angle=n*2.4;
    const point=[Math.round(10*(origin[0]+r*Math.cos(angle)))/10,Math.round(10*(origin[1]+r*Math.sin(angle)))/10,origin[2]];
    // Do not slide a blockage farther along the same line of travel.
    if(lateral(point)<lateral(origin)+.18||!freeToMove(p,point,origin)||!valid(p,point))continue;
    orient(p,point);
    const gain=openness(j)-before;
    // Preserve other travelled routes and prefer clearance on both
    // shoulders over a shorter move that barely opens this cross-section.
    if(gain>=4&&lane(j.x,j.z)&&routes.every(q=>lane(q.x,q.z))){
     candidates.push({point,value:gain-3*r+3*Math.min(1.95,lateral(point))})
    }
   }
   // Use the same side step as observeWalk plus the piece's walking
   // clearance. Prefer a full passing lane to a partial improvement.
   const clears=point=>lateral(point)>=.94+Math.max(...p.extent)+.25;
   for(const {point} of candidates.sort((a,b)=>Number(clears(b.point))-Number(clears(a.point))||b.value-a.value)){
    if(options.length&&clears(options[0][p.id])&&!clears(point))break;
    if(options.some(plan=>Math.hypot(plan[p.id][0]-point[0],plan[p.id][1]-point[1])<.56))continue;
    orient(p,point);
    const plan={...current,[p.id]:point};
    if(!unsafe(plan).length&&accessible(true))options.push(plan);
    if(options.length===3)break
   }
  }finally{orient(p,origin)}
  if(options.length)return {options,id:p.id,before}
 }
 return {options:[]}
}
let pending=null;
export function requestRepair(idle=true){
 if(draft||pending)return;
 const jam=!needsRepair&&idle&&jams.filter(j=>j.score>=2).sort((a,b)=>b.score-a.score)[0];
 if(!needsRepair&&!jam)return;
 const {options,id,before}=jam?widen(jam):{options:repairs(current)};
 if(jam&&!options.length){jams=jams.filter(j=>j!==jam);return}
 if(!options.length){
  needsRepair=false;
  $('line').textContent='ยังเว้นระยะขยับได้ไม่พอ พักการใช้งานชิ้นที่เสี่ยงไว้ก่อน ลองเก็บของในเมนูจัดเฟอร์นิเจอร์';
  return
 }
 pending={token:crypto.randomUUID(),options,plan:current,jam,id,before};
 send('layoutSuggest',{token:pending.token,before:current,options,aisle:id})
}
export function applyChoice(message,allowed){
 if(!pending||pending.token!==message.token)return;
 const {plan,options,token,jam,id,before}=pending;pending=null;
 const next=options[message.index];
 if(!allowed||draft||current!==plan||!next)return;
 // Revalidate with the current geometry, even if the model took a long time.
 if(jam&&!freeToMove(items.get(id),next[id]))return;
 const old=placed(plan).map(p=>[p,p.position,p.node.visible]);
 try{
  for(const [p] of old){orient(p,next[p.id]||p.origin);p.node.visible=true}
  if(!unsafe(next).length&&accessible(!!jam)&&(!jam||lane(jam.x,jam.z)&&openness(jam)>=before+4)){
   if(jam){nextChange=performance.now()+60000;jams=[]}
   send('layoutApply',{token})
  }
 }finally{
  for(const [p,pos,visible] of old){orient(p,pos);p.node.visible=visible}
 }
}
export function obstacles(){
 const all=fixtures.map(volume=>({volume}));
 for(const part of items.values()){
  if(!part.node.visible)continue;
  const volume=space(part,part.position);
  const solids=volume.spans.filter(s=>!s.from.s.mat);
  all.push({part,volume:{...volume,spans:solids},rest:part.spec?space(part,part.position,true):null})
 }
 return all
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
 return {x:part.position[0]+.59*Math.sin(r),z:part.position[1]+.59*Math.cos(r),r}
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
 return Array.from(items.values()).filter(p=>p.node.visible&&p.spec&&!p.held)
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
 const part={id:'proposal',base:0,spec,item:object,node:new T.Group(),radius:motionRadius(spec,size),extent:clearance(size,spec)};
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
 rejected=null;chosen=part;ring.removeFromParent();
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
 if(!valid(chosen,next)){
  rejected=next;hint('ตำแหน่งนี้อาจชน กดจัดให้พอดีเพื่อหาที่ว่างใกล้ ๆ');return false
 }
 rejected=null;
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
  $('prefs').close();draft={...current};undo=[];pending=null;
  document.body.classList.add('arranging');$('floorTools').hidden=false;
  hint(needsRepair?'พบระยะขยับทับกัน กดจัดให้พอดีเพื่อลองผังใหม่':'ลากโต๊ะ โซฟา หรือต้นไม้ไปวาง เลือกของสะสมเพิ่มได้');list()
 };
 $('customPiece').onchange=e=>{if(e.target.value)add(e.target.value)};
 $('piece').onchange=e=>select(items.get(e.target.value));
 $('cancelFloor').onclick=finish;
 $('saveFloor').onclick=()=>{
  if(unsafe(draft).length){hint('ยังมีชิ้นที่ขยับแล้วอาจชนกัน ลองกดจัดให้พอดี');return}
  $('saveFloor').disabled=true;send('layoutSave',{data:draft})
 };
 $('repairFloor').onclick=()=>{
  const target=chosen&&rejected?{...draft,[chosen.id]:rejected}:draft;
  if(!unsafe(target).length){hint('ทุกชิ้นมีระยะขยับเพียงพอแล้ว');return}
  const [next]=repairs(target);
  if(!next){hint('ยังหาผังที่ปลอดภัยไม่ได้ ลองเก็บของบางชิ้นก่อน');return}
  snapshot();restore(next);hint('จัดระยะขยับและตรวจทางเดินแล้ว กดย้อนกลับได้')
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
