import {rememberComponents} from './room-space.js';
import {observeWalk,obstacles,accessAngles,standOff,motionRadius,clearance,approach,stations,planSpot,fixture,startFloor,addPiece,finishFloor,blocked,couch,editing,layoutKey} from './layout.js';
import {lightFrame,windowPane} from './climate.js';
import {Passage} from './passage.js';
import {Traffic} from './traffic.js';
import {capturePose,restorePose} from './body-path.js';
import {guardedPose,rollbackGuard} from './guard.js';
import {duration,relax,resetJoint} from './motion.js';
import {seated,furnishing,sculpture} from './solids.js';
import {dress,dayNumber,deskStyle} from './wardrobe.js';
import * as T from './three.module.js';
import {RoundedBoxGeometry} from './RoundedBoxGeometry.js';
import {mergeGeometries} from './BufferGeometryUtils.js';
const pi=Math.PI, cos=Math.cos, sin=Math.sin, V=T.Vector3;
const render=new T.WebGLRenderer({canvas:document.querySelector('#scene'),alpha:true,antialias:true,powerPreference:'low-power'});
render.setPixelRatio(Math.min(devicePixelRatio,1.45));
render.shadowMap.enabled=true; render.shadowMap.type=T.PCFSoftShadowMap;
const scene=new T.Scene(), camera=new T.OrthographicCamera(-9,9,6,-6,.1,100);
const hemisphere=new T.HemisphereLight(0xffeee0,0xffcfac,1.9),lamps=new T.PointLight(0xffb365,0,13,1.6);
lamps.position.set(3.6,3.7,-1);scene.add(hemisphere,lamps);
const sun=new T.DirectionalLight(0xffe2b5,2.25);
sun.position.set(-6,10,-3);sun.castShadow=true;sun.shadow.mapSize.set(2048,2048);
Object.assign(sun.shadow.camera,{left:-17,right:17,top:16,bottom:-16,near:.5,far:48});
sun.shadow.normalBias=.018;sun.shadow.bias=-.0005;scene.add(sun);
const fill=new T.DirectionalLight(0xfff4e9,1.05);fill.position.set(5,7,8);scene.add(fill);
import {themes,roomPreset,scenery,skinTones,hairColors,shirts,outfit} from './styles.js';
let wood,honey,design;
const cream=0xffefd2,dark=0x533637,black=0x2a2831,brass=0xffb34a,leaf=0x629238;
function setTheme(value){
 design=value;
 const t=themes[value.theme];wood=t[3];honey=t[4];sun.color.setHex(t[11]);
 document.body.style.background='radial-gradient(ellipse at 46% 39%,'+t[9]+','+t[10]+' 95%)'
}
setTheme(roomPreset(0));
let materials=new Map(),geos=new Map(),world,people=[],focus='',near=false,num=-1,boards=[],content=null;
function group(p,x=0,y=0,z=0,r=0){let g=new T.Group();g.position.set(x,y,z);g.rotation.y=r;p.add(g);return g}
function material(c){
 if(c?.isMaterial)return c;
 if(!materials.has(c))materials.set(c,new T.MeshStandardMaterial({color:c,roughness:.83}));
 return materials.get(c)
}
function mesh(p,g,c,x,y,z){
 const o=new T.Mesh(g,material(c));o.position.set(x,y,z);o.castShadow=o.receiveShadow=true;p.add(o);return o
}
function geo(k,make){if(!geos.has(k))geos.set(k,make());return geos.get(k)}
function box(p,c,x,y,z,w,h,d,r=0){
 const g=r?geo([w,h,d,r].join(),()=>new RoundedBoxGeometry(w,h,d,1,r)):geo('b',()=>new T.BoxGeometry());
 const o=mesh(p,g,c,x,y,z);if(!r)o.scale.set(w,h,d);return o
}
function ball(p,c,x,y,z,w,h=w,d=w){
 const o=mesh(p,geo('s',()=>new T.SphereGeometry(1,16,12)),c,x,y,z);o.scale.set(w,h,d);return o
}
function cyl(p,c,x,y,z,w,h,t=1){
 const o=mesh(p,geo('c'+t,()=>new T.CylinderGeometry(1,t,1,24)),c,x,y,z);o.scale.set(w,h,w);return o
}
function surface(w,h,draw,basic=false){
 const canvas=document.createElement('canvas');canvas.width=w;canvas.height=h;
 const ctx=canvas.getContext('2d');draw(ctx,w,h);
 const map=new T.CanvasTexture(canvas);map.colorSpace=T.SRGBColorSpace;map.anisotropy=4;
 return basic?new T.MeshBasicMaterial({map}):new T.MeshStandardMaterial({map})
}
function pic(p,m,x,y,z,w,h){const o=mesh(p,geo('p',()=>new T.PlaneGeometry()),m,x,y,z);o.scale.set(w,h,1);o.castShadow=false;return o}
const shadow=surface(128,128,c=>{let g=c.createRadialGradient(64,64,2,64,64,64);g.addColorStop(0,'#33130099');g.addColorStop(1,'#381d0000');c.fillStyle=g;c.fillRect(0,0,128,128)},true);
shadow.transparent=true;shadow.depthWrite=false;
function shade(p,x,z,w,d,y=.013){let o=pic(p,shadow,x,y,z,w,d);o.rotation.x=-pi/2;o.userData.ignoreClearance=true;return o}
function merge(p,solid=true){
 if(solid)rememberComponents(p);
 p.updateWorldMatrix(true,true);
 const inverse=p.matrixWorld.clone().invert(), bins=new Map(),old=[];
 p.traverse(o=>{if(!o.isMesh||o.material.map||o.userData.keep)return;
 let g=o.geometry.index?o.geometry.toNonIndexed():o.geometry.clone();
 g.applyMatrix4(new T.Matrix4().multiplyMatrices(inverse,o.matrixWorld));
 if(!bins.has(o.material))bins.set(o.material,[]);
 bins.get(o.material).push(g);old.push(o)});
 old.forEach(o=>o.removeFromParent());
 bins.forEach((arr,m)=>{const o=mesh(p,mergeGeometries(arr),m,0,0,0);o.geometry.userData.merged=true;arr.forEach(g=>g.dispose())})
}
const hues=shirts.map(s=>parseInt(s,16));
function plant(p,x,y,z,s=1){
 let g=group(p,x,y,z);g.scale.setScalar(s);
 cyl(g,cream,0,.26,0,.31,.5,.72);cyl(g,0xe2b88b,0,.48,0,.325,.09);
 cyl(g,dark,0,.53,0,.28,.025);
 for(let i=0;i<11;i++){let a=i*2.4,b=group(g,0,.54,0,a);
 const h=.45+.41*(i%4)/3;
 let l=ball(b,[0x658f1f,0x96ae34,0x447035][i%3],0,h*.46,.21,.122,h*.59,.07);
 l.rotation.x=.56+(i%3)*.16}
 shade(g,0,0,1,.9)
}
function cup(p,x,y,z,c=brass){
 cyl(p,c,x,y+.13,z,.129,.24,.83);cyl(p,0x522716,x,y+.25,z,.1,.009);
 mesh(p,geo('ring',()=>new T.TorusGeometry(.068,.022,8,16)),c,x+.13,y+.14,z)
}
function sofa(p,x,z,r){
 const g=group(p,x,0,z,r);
 shade(g,0,.18,4.85,2.6);
 for(let i of [-1,1]){
 for(let k of [-1,1])cyl(g,wood,i*1.43,.2,k*.51,.078,.4);
 box(g,themes[design.theme][7],i*1.56,.75,0,.4,.97,1.55,.15);
 box(g,themes[design.theme][8],i*.69,.68,.14,1.36,.32,1.25,.12);
 box(g,themes[design.theme][7],i*.7,1.16,-.48,1.43,1,.41,.18).rotation.x=-.12;
 box(g,i>0?0x388f84:0xffab28,i*.97,1.11,-.08,.62,.62,.23,.12).rotation.z=i*.2}
 box(g,themes[design.theme][7],0,.395,0,3.2,.34,1.49,.12);
 const rug=cyl(g,0xf3d49e,0,.022,1.1,2.34,.035);rug.scale.z=1.74;rug.userData.walkable=true;
 let t=group(g,0,.05,2.26);cyl(t,wood,0,.45,0,1.04,.13).scale.z=.53;
 for(let i of [-1,1])for(let j of [-1,1])cyl(t,dark,i*.63,.23,j*.23,.05,.44);
 plant(t,-.5,.52,0,.39);box(t,black,.36,.56,0,.55,.08,.29,.045);
 for(let i of [-1,1])box(t,i>0?0xf24f34:0x269bb9,.36+.28*i,.56,0,.12,.085,.3,.04);
}
const screenMat=surface(320,180,()=>{},true);
let officeName='';
function redraw(data){
 content=data;
 const c=screenMat.map.image.getContext('2d');
 c.fillStyle='#19423f';c.fillRect(0,0,320,180);
 if(data?.kind==='image'){
 let img=new Image();img.onload=()=>{if(content===data){c.drawImage(img,0,0,320,180);screenMat.map.needsUpdate=true}};
 img.src='data:image/jpeg;base64,'+data.body
 }else if(data){
 c.fillStyle='#fff3d4';c.fillRect(0,0,320,180);c.fillStyle='#3b342c';c.font='bold 18px Anuphan';
 const s=data.body.replace(/[#\n*]/g,' ');
 for(let i=0;i<5;i++)c.fillText(s.slice(i*24,i*24+24),16,32+i*30,288)
 }else{
 if(design.theme!==0){
  c.save();c.scale(.5,.5625);scenery(c,design.view);c.restore()
 }else{
 let g=c.createLinearGradient(0,0,0,170);g.addColorStop(0,'#f2a247');g.addColorStop(1,'#ffdaa1');c.fillStyle=g;c.fillRect(0,0,320,180);
 c.fillStyle='#fff7c1';c.beginPath();c.arc(205,65,36,0,2*pi);c.fill();
 for(let i=0;i<3;i++){c.fillStyle=['#bf8b50','#679065','#2d685b'][i];c.beginPath();c.moveTo(0,180);for(let x=0;x<321;x+=4)c.lineTo(x,95+i*26+17*sin(x/50+i*2));c.lineTo(320,180);c.fill()}
 }
 c.fillStyle='white';c.font='bold 25px Anuphan';c.fillText(officeName,18,37,267)
 }
 screenMat.map.needsUpdate=true
}
redraw(null);
export function sampleDesk(actor,art){
 const preview=new T.Group();
 const info=desk(preview,0,0,Math.PI,0,actor,art);
 preview.userData.size=new V(3,2.26,2.7);
 preview.userData.screen=info.screen;
 preview.scale.setScalar(.84);return preview
}
function desk(p,x,z,r,i,actor,art=latest.objects?.[latest.deskArt?.[actor.id]]){
 const {vibe:style,color,side}=deskStyle(actor,latest.dressModes?.[actor.id]);
 let g=group(p,x,0,z,r),c=hues[color%8];
 const tidy=style==='เรียบ';
 const lampOn=style==='โคมไฟ'||style==='creative';
 if(lampOn){
 const lamp=group(g,.98*side,1.18,.76);
 lamp.rotation.y=side<0?pi:0;
 cyl(lamp,0xc15228,0,0,0,.14,.065);
 box(lamp,0xdc5727,.12,.45,0,.044,.93,.05).rotation.z=-.26;
 box(lamp,0xd95b26,-.04,1.055,0,.068,.693,.061).rotation.z=.99;
 ball(lamp,brass,.227,.898,0,.067);
 cyl(lamp,0xea6a2a,-.38,1.18,0,.112,.283,2).rotation.z=-.52;
 ball(lamp,glow[1],-.472,1.061,0,.133);
 }
 shade(g,0,.05,3.8,2.65);
 const rug=cyl(g,[0x518985,0xc39e77,0x66928e][i%3],0,.03,0,1.68,.045);rug.scale.z=1.37;rug.userData.walkable=true;
 for(let s of [-1,1])for(let k of [-1,1]) box(g,dark,s*1.07,.53,.57+k*.41,.105,1.03,.105,.02);
 box(g,wood,0,1.03,.57,2.52,.15,1.14,.06);box(g,honey,0,1.115,.57,2.57,.08,1.18,.037);
 box(g,black,0,1.18,.92,.52,.05,.28,.023);box(g,black,0,1.36,.94,.09,.39,.09);
 let monitor=group(g,0,1.7,.88,pi);monitor.rotation.x=-.1;
 box(monitor,black,0,0,0,1.25,.8,.079,.05);
 const screen=surface(320,180,ctx=>ctx.drawImage(screenMat.map.image,0,0),true);
 pic(monitor,screen,0,0,.044,1.16,.68);
 box(monitor,0x464649,0,0,-.046,.13,.13,.014,.007);
 box(g,black,0,1.19,.34,.78,.042,.27,.02);
 for(let k=0;k<3;k++)for(let j=0;j<10;j++)box(g,0x686569,j*.073-.33,1.218,.273+k*.07,.057,.012,.042);
 ball(g,black,-.57,1.2,.35,.084,.047,.119);
 if(!tidy){
  box(g,c,0,1.166,.345,1.46,.014,.515,.006);
  if(style==='active'){
   cyl(g,c,side,1.426,.8,.144,.507);cyl(g,black,side,1.727,.8,.1,.093);
   ball(g,0xef7a38,side*.98,1.344,.304,.165);
   mesh(g,geo('sport',()=>new T.TorusGeometry(.163,.011,6,18)),black,side*.98,1.344,.304)
  }else if(style==='creative'){
   cyl(g,c,side*.998,1.316,.261,.132,.302);
   for(let j=0;j<5;j++)cyl(g,hues[j],side*.998+(j-2)*.036,1.56,.26,.018,.344).rotation.z=(2-j)*.16
  }else if(style==='polished'){
   for(let j=0;j<4;j++){
    const xx=side*(.795+j*.115);
    box(g,j===0?c:0x374454,xx,1.45,.79,.102,.56,.379,.012);
    box(g,cream,xx,1.43,.593,.065,.156,.014)
   }
   box(g,dark,side*.98,1.2,.284,.369,.065,.359,.024)
  }else{
   if(!lampOn)plant(g,side,1.16,.82,style==='ต้นไม้'?.64:.43);
   for(let j=0;j<(style==='หนังสือ'||style==='quiet'?4:2);j++)
    box(g,j%2===0?c:cream,side*.981,1.205+j*.077,.304,.464,.075,.29,.02).rotation.y=.12
  }
  if(!art)cup(g,-side*.958,1.16,.48,c)
 }
 let deskLight=null;
 if(art){
  const item=sculpture(art.parts,.585);
  if(art.use==='light')deskLight=item;
  item.position.set(-side*.96,1.16,.65);item.rotation.y=pi;g.add(item)
 }
 const seat=group(g,0,0,-.76);
 cyl(seat,black,0,.32,0,.066,.6);
 for(let j=0;j<5;j++){let leg=group(seat,0,.13,0,j*2*pi/5);
 box(leg,black,0,0,.22,.06,.07,.49);ball(leg,black,0,-.045,.44,.07)}
 box(seat,c,0,.53,-.07,.85,.14,.62,.065);
 box(seat,c,0,.956,-.439,.83,.82,.16,.076).rotation.x=-.1;
 return {x:x-.76*sin(r),z:z-.76*cos(r),r,cx:x,cz:z,screen,deskLight}
}
function books(p,x,z,r){
 const g=group(p,x,0,z,r);shade(g,0,0,4,1.4);
 for(let i=0;i<=3;i++){
 box(g,wood,0,.1+i*.72,0,3.34,.11,.78,.025);
 box(g,wood,-1.61+i*1.07,1.14,0,.105,2.22,.78,.022)
 }
 for(let i=0;i<3;i++){
 box(g,0xce9050,-1.07+i*1.07,.414,0,.89,.52,.65,.04);
 box(g,0x835336,-1.07+i*1.07,.49,.334,.3,.067,.013,.006);
 for(let j=0;j<5;j++){let h=.43+.16*Math.abs(sin(i+j));
 box(g,[0x4f8373,0x9d5134,0xffd790,0x35566b,cream][(j+i)%5],-1.42+i*1.07+j*.175,.88+h/2,0,.155,h,.52,.019);
 box(g,brass,-1.42+i*1.07+j*.175,1.03,.265,.14,.027,.015)}
 }
 plant(g,-1.1,2.32,.02,.75);
 ball(g,0x66accc,.76,2.57,0,.296);cyl(g,brass,.76,2.36,0,.22,.09);
 for(let i=0;i<3;i++)box(g,hues[i],-1.07+i*1.07,1.82,0,.65,.39,.5,.05);
 fixture(g)
}
function windowFrame(p,x){
 let g=group(p,x,2.4,.17);
 let sky=surface(640,320,c=>scenery(c,design.view),true);
 sky.userData.roomOnly=true;windowPane(sky,design.view);
 pic(g,sky,0,0,.02,4.92,2.48);
 for(let i=-3;i<=3;i++)box(g,wood,i*.826,0,.11,.087,2.61,.15,.02);
 for(let i=-1;i<=1;i++)box(g,wood,0,i*1.255,.11,5.09,.115,.17,.015);
 box(g,honey,0,-1.38,.23,5.32,.16,.54,.04)
}

const seats=[], rest=[];
const glow=[0xff9756,0xffefab,0x8bf9ef,0xe3abff].map(color=>new T.MeshBasicMaterial({color}));
const title=surface(600,160,()=>{},true);
export function nameOffice(value,force=false){
 if(officeName===value&&!force)return;
 officeName=value;
 const c=title.map.image.getContext('2d'),w=600,h=160;
 c.fillStyle='#'+wood.toString(16).padStart(6,'0');c.fillRect(0,0,w,h);c.fillStyle='#ffe8b8';c.font='bold 92px Anuphan';c.textAlign='center';c.fillText(value,300,109,361);
 for(let i of [-1,1]){c.fillStyle='#acc74d';c.beginPath();c.ellipse(300+i*220,78,39,15,-i*.65,0,pi*2);c.fill()}
 title.map.needsUpdate=true;
 if(!content)redraw(null);
}
document.fonts.ready.then(()=>nameOffice(officeName,true));
export function trialPerson(scene,actor){
 const live=people.find(p=>p.name===actor?.name);
 const traits=live?.signature?JSON.parse(live.signature):null;
 return person(scene,live?.i??(Number(actor?.avatar)||0),live?.look??(Number(actor?.look)||0),'',true,traits)
}
function person(p,i,look,name,preview=false,traits=null){
 const style=traits||outfit(i,look),cut=style.hair,hat=style.accessory;
 const skin=skinTones[style.skin],hair=hairColors[style.tint],shirt=hues[look%8];
 const node=group(p,0,0,5.5),body=group(node,0,.89,0),head=group(body,0,.93,0),arms=[],legs=[],eyes=[];
 shade(node,0,0,1.35,.84,.061);
 ball(body,shirt,0,.3,0,.351,.421,.25);
 cyl(body,skin,0,.63,0,.162,.2);
 box(body,shirt,0,.12,0,.63,.32,.47,.14);
 ball(head,skin,0,.03,0,.466,.51,.453);
 ball(head,hair,0,.221,-.092,.498,.446,.469);
 if(cut===1||cut===4||cut===5){
  ball(head,hair,0,.03,-.16,.53,.51,.41);
  if(cut===5){
   ball(head,shirt,0,.35,-.5,.16);
   ball(head,hair,0,.01,-.58,.24,.46,.2).rotation.x=.32
  }else for(const s of cut===1?[1]:[-1,1]){
   ball(head,hair,s*(cut===1?.22:.414),.48,-.21,.22);
   ball(head,shirt,s*.378,.31,-.123,.08)
  }
 }
 if(cut===3)for(let j=0;j<14;j++){
  let a=j*pi/7;
  ball(head,hair,.408*sin(a),.33+.065*cos(a*4),.371*cos(a)-.041,.192)
 }
 for(let k=0;k<6;k++){
 let a=-1+k*.4;
 let bang=ball(head,hair,.372*a,.373-.126*a*a,.265-.12*a*a,.176,.20+(k%2)*.048,.173);
 bang.rotation.z=.43-.24*a
 }
 for(const side of [-1,1]){
 ball(head,skin,side*.456,.012,0,.095,.115,.077);
 let eye=group(head,side*.19,.042,.418);
 eyes.push(eye);
 ball(eye,0x281919,0,0,0,.05,.079,.033);ball(eye,0xffffff,-.012,.029,.025,.016);
 ball(head,0xef8468,side*.271,-.071,.356,.068,.035,.022);
 if(hat===1){
 let glasses=mesh(head,geo('glasses',()=>new T.TorusGeometry(.144,.016,6,24)),0x342528,side*.19,.048,.466);
 glasses.scale.y=.94;
 box(head,black,0,.061,.47,.095,.02,.025)
 }
 const arm=group(body,.317*side,.497,0);arms.push(arm);
 ball(arm,shirt,0,-.151,0,.128,.199,.14);
 const elbow=group(arm,0,-.29,0);arm.userData.elbow=elbow;
 ball(elbow,skin,0,-.093,.032,.091,.18,.1);
 arm.userData.palm=ball(elbow,skin,0,-.26,0,.11);
 let leg=group(body,.157*side,-.025,0);legs.push(leg);
 box(leg,0x304254,0,-.214,0,.26,.442,.26,.104);
 let knee=group(leg,0,-.408,0);
 box(knee,0x304254,0,-.146,0,.227,.339,.237,.075);
 box(knee,cream,0,-.345,.061,.25,.18,.371,.076);
 leg.userData.knee=knee;
 }
 ball(head,skin,0,-.022,.46,.05,.043,.057);
 let lips=mesh(head,geo('lips',()=>new T.TorusGeometry(.079,.012,6,12,2.14)),0x842f29,0,-.097,.443);
 lips.rotation.z=3.64;
 if(cut===2){
   ball(head,hair,0,.11,-.23,.542,.565,.364);
   for(let d of [-1,1])ball(head,hair,d*.417,-.014,-.025,.154,.325,.227)
 }
 if(hat===3){
   for(let j=0;j<5;j++)ball(head,cream,-.36+.066*sin(j*2*pi/5),.24+.066*cos(j*2*pi/5),.455,.052);
   ball(head,brass,-.36,.24,.488,.047)
 }else if(hat===2){
   ball(head,shirt,0,.463,-.025,.55,.311,.565);
   ball(head,shirt,0,.418,.294,.537,.061,.431);
   ball(head,cream,0,.59,.462,.073)
 }else if(hat===4){
   const band=mesh(head,geo('audioBand',()=>new T.TorusGeometry(.567,.052,8,26,pi)),black,0,.095,0);
   band.scale.y=1.11;
   for(const side of [-1,1]){
    ball(head,black,side*.56,.048,0,.119,.215,.212);
    ball(head,shirt,side*.63,.048,0,.09,.163,.157)
   }
 }else if(hat===5){
   for(const side of [-1,1]){
    cyl(head,hair,side*.36,.59,-.04,.014,.34,13).rotation.z=-side*.38;
    cyl(head,0xf5959d,side*.36,.572,.079,.009,.21,11).rotation.z=-side*.38
   }
 }else if(hat===6){
   ball(head,shirt,0,.559,-.025,.582,.223,.531).rotation.z=.19;
   ball(head,black,-.038,.77,0,.049,.078,.049)
 }
 if(style.outfit===1){
  box(body,0x305689,0,.15,0,.65,.31,.504,.098);
  box(body,0x396497,0,.307,.222,.39,.241,.065,.025);
  for(const side of [-1,1]){
   box(body,0x396497,side*.155,.489,.194,.087,.334,.072,.019).rotation.z=-side*.14;
   ball(body,brass,side*.142,.407,.26,.032)
  }
 }else if(style.outfit===2){
  ball(body,shirt,0,.593,-.16,.417,.212,.289);
  for(const side of [-1,1])cyl(body,cream,side*.08,.48,.249,.015,.236);
  box(body,shirt,0,.19,.242,.35,.126,.061,.025)
 }else if(style.outfit===3){
  for(const side of [-1,1])box(body,cream,side*.123,.526,.214,.142,.346,.061,.019).rotation.z=-side*.66;
  ball(body,0xb32f33,0,.364,.274,.061,.126,.038)
 }else if(style.outfit===4){
  box(body,cream,0,.32,.23,.173,.565,.049,.021);
  for(let n=0;n<3;n++)ball(body,0x634033,0,.181+n*.129,.269,.023)
 }
 const label=document.createElement('div');label.className='label';label.textContent=name;if(!preview)document.querySelector('#words').append(label);
 const book=group(body,0,.21,.49);
 for(let side of [-1,1]){
  let page=group(book,side*.157,0,0,-side*.25);
  box(page,0x2e7056,0,0,0,.32,.396,.057,.025);
  box(page,cream,0,.012,-.035,.29,.357,.029,.012)
 }
 book.rotation.x=.48;book.visible=false;
 const mug=group(body);cup(mug,0,0,0,0xff9556);mug.visible=false;
 const can=group(body,.085,.36,.56);can.visible=false;
 cyl(can,0x3caaa1,0,0,0,.17,.27);
 cyl(can,0x478f86,.07,.06,.24,.042,.34).rotation.x=1.23;
 const drops=Array.from({length:5},()=>{const b=ball(node,0x6acaff,0,0,0,.028,.06,.028);b.userData.particle=true;b.visible=false;return b});
 return {node,body,arms,legs,eyes,head,label,name,i,look,book,mug,can,drops,goal:null,phase:i*12,last:0,walking:true,until:0,pose:0}
}
function collectible(id){
 const g=group(world);
 shade(g,0,0,1.13,1.13);
 cyl(g,wood,0,.24,0,.39,.48,.95);cyl(g,honey,0,.5,0,.435,.087);
 if(id==='cat'){
  ball(g,cream,0,.76,0,.23,.26,.21);ball(g,cream,0,1.05,0,.277,.23,.222);
  for(const s of [-1,1]){
   cyl(g,cream,s*.166,1.256,0,.015,.23,7);
   ball(g,black,s*.104,1.081,.203,.026,.039,.022)
  }
  ball(g,0xe68a77,0,1.025,.223,.033);
  ball(g,brass,0,.87,.211,.057);
  ball(g,cream,.244,.896,.086,.078,.172,.078).rotation.z=-.34
 }else if(id==='globe'){
  cyl(g,brass,0,.67,0,.064,.32);ball(g,0x3b8dbb,0,1.076,0,.333);
  for(let j=0;j<8;j++)ball(g,0x83b05c,.3*sin(j*2),.112*sin(j*4),.3*cos(j*2),.081,.135,.085);
  mesh(g,geo('orbit',()=>new T.TorusGeometry(.414,.027,8,32)),brass,0,1.076,0).rotation.y=.55
 }else{
  cyl(g,black,0,.597,0,.216,.11);cyl(g,brass,0,.774,0,.065,.38);
  cyl(g,brass,0,1.098,0,.259,.409,.43);
  for(let s of [-1,1])mesh(g,geo('trophy',()=>new T.TorusGeometry(.119,.032,7,21)),brass,s*.236,1.125,0)
 }
 merge(g);addPiece(id,'souvenir',g,0,0,0)
}
let roomW,depth,rows,baseScale,focusPoint=new V(0,1,0),targetZoom=1;
let decor='';
function room(count,staff){
 if(world){
 scene.remove(world);world.traverse(o=>{if(o.geometry?.userData.merged)o.geometry.dispose();if(o.material?.userData.roomOnly){o.material.map?.dispose();o.material.dispose()}})
 }
 world=group(scene);let p=group(world);
 for(const d of seats){d.screen.map.dispose();d.screen.dispose()}
 seats.length=rest.length=0;rows=Math.max(2,Math.ceil(count/3));
 // Leave lateral entry lanes and a clear aisle between occupied chairs.
 roomW=count>3?10.4:8.3;depth=count>3?8.25+(rows-2)*2.25:5.75;
 const w=roomW,d=depth,l=2.92,angle=Math.atan(l/w),len=Math.hypot(w,l);
 let floor=new T.Shape();
 const corners=[[-w,-d+l],[0,-d],[w,-d+l],[w,d-2.8],[w*.58,d],[w*-.58,d],[-w,d-2.8]];
 corners.forEach(([x,z],i)=>floor[i?'lineTo':'moveTo'](x,-z));floor.closePath();
 let bottom=mesh(p,new T.ExtrudeGeometry(floor,{depth:.38,bevelThickness:.074,bevelSize:.074,bevelSegments:2}),wood,0,-.506,0);
 bottom.geometry.userData.merged=true;
 bottom.rotation.x=-pi/2;

 const face=new T.ShapeGeometry(floor);
 let uv=face.attributes.uv;
 for(let i=0;i<uv.count;i++)uv.setXY(i,(uv.getX(i)+w)/(2*w),(uv.getY(i)+d)/(2*d));
 face.userData.merged=true;
 let planks=surface(2048,1440,(c,W,H)=>{
 let seed=81;const rand=()=>((seed=seed*16807%2147483647)/2147483647);
 c.fillStyle=themes[design.theme][6];c.fillRect(0,0,W,H);
 if(design.floor===1){
  for(let y=0;y<H;y+=140)for(let x=0;x<W;x+=140){
   c.fillStyle=(x+y)%280?'#ffffff22':'#ffffff09';c.fillRect(x,y,138,138);
   c.strokeStyle='#492e422f';c.lineWidth=2;c.strokeRect(x,y,140,140);
   c.fillStyle='#fff7dc66';c.save();c.translate(x,y);c.rotate(.785);c.fillRect(-10,-10,20,20);c.restore()
  }
 }else if(design.floor===2){
  for(let y=0;y<H;y+=160)for(let x=0;x<W;x+=160){
   c.save();c.translate(x+80,y+80);if((x+y)%320)c.rotate(pi/2);
   for(let j=-80;j<80;j+=40){c.fillStyle=rand()<.5?'#fff3d728':'#32132713';c.fillRect(j,-80,38,158)}
   c.restore()
  }
 }else for(let y=0;y<H;y+=49){
  for(let x=rand()*500-500;x<W;x+=502){
   c.fillStyle=['#ffffff0c','#ffcb9110','#47194010','#feffeb15','#33200a0b'][Math.floor(rand()*5)];
   c.fillRect(x,y,503,50);
   c.fillStyle='#68351870';c.fillRect(x,y,502,1.6);c.fillRect(x,y,1.6,49);
   c.fillStyle='#fff0a761';c.fillRect(x,y+2,502,1);
   for(let j=0;j<55;j++){
    let dx=rand()*380,dy=rand()*47;
    c.strokeStyle=j%2?'#6835181a':'#fff6b81c';c.lineWidth=rand()*1.75;c.beginPath();
    c.moveTo(x+dx,y+dy);c.quadraticCurveTo(x+dx+40,y+dy+4*rand(),x+dx+rand()*116,y+dy);c.stroke()
   }
  }
 }
 c.save();c.translate(387,263);c.transform(.93,-.34,.61,.94,0,0);
 c.shadowBlur=14;c.shadowColor='#ffe78e';c.fillStyle=design.view>=4?'#97cfff49':'#ffe48a9c';
 for(let k=0;k<6;k++)for(let j=0;j<2;j++)c.fillRect(108*k,145*j,95,130);
 c.restore();
 },false);
 planks.userData.roomOnly=true;
 const deck=mesh(p,face,planks,0,0,0);deck.rotation.x=-pi/2;deck.castShadow=false;
 for(let i=3;i<7;i++){
 let [x,z]=corners[i],[x2,z2]=corners[(i+1)%7],r=Math.atan2(z-z2,x2-x);
 let rail=box(p,honey,(x+x2)/2,-.05,(z+z2)/2,Math.hypot(x-x2,z-z2)+.06,.15,.14,.047);rail.rotation.y=r
 }
 for(let side of [-1,1]){
 let g=group(p,side*w/2,0,-d+l/2,-side*angle);
 box(g,themes[design.theme][5],0,2.0,0,len+.15,4,.23,.08);
 for(let y of [.18,4])box(g,honey,0,y,0,len+.29,.16,.32,.046);
 box(g,honey,side*len/2,2,0,.244,4,.32,.06);
 if(side<0){
 windowFrame(g,.85);plant(g,3.71,.02,.66,1.28);
 const clock=group(g,-2.66,3.22,.18);
 cyl(clock,wood,0,0,0,.421,.1).rotation.x=pi/2;
 cyl(clock,cream,0,0,.061,.363,.03).rotation.x=pi/2;
 for(let j=0;j<12;j++)box(clock,dark,sin(j*pi/6)*.294,cos(j*pi/6)*.294,.089,.019,.055,.02).rotation.z=-j*pi/6;
 box(clock,dark,.075,.088,.103,.029,.244,.013).rotation.z=-.72;
 box(clock,dark,-.07,.04,.104,.028,.193,.014).rotation.z=1.1;
 ball(clock,dark,0,0,.107,.032);
 }else{
 box(g,wood,-1.51,3.24,.2,3.06,.88,.157,.076);pic(g,title,-1.51,3.24,.287,2.93,.77);
 for(let x of [-2.65,-.4])cyl(g,dark,x,3.81,.21,.02,.58);
 box(g,honey,-1.49,1.86,.205,3.54,1.68,.12,.065);
 for(let j=0;j<3;j++){
 box(g,cream,-2.57+1.068*j,1.88,.295,1.01,.95,.075,.026);
 pic(g,screenMat,-2.57+1.068*j,1.88,.335,.91,.79);
 ball(g,wood,-2.57+1.068*j,2.41,.35,.063)
 }
 box(g,black,2.44,2.71,.235,3.13,1.94,.1,.043);
 pic(g,screenMat,2.44,2.71,.3,2.98,1.79)
 }
 if(design.decor===0)for(let a of [-1,1])for(let j=0;j<7;j++){
 let e=ball(g,j%2?leaf:0x96ad28, a*(len/2-.43)+.104*sin(3*j),3.89-.145*j,.24,.134,.186,.108);e.rotation.z=.66*cos(j*3)
 }else if(design.decor===1){
  for(const a of [-1,1]){
   const x=a*(len/2-.52);
   cyl(g,dark,x,3.79,.38,.024,.49);
   ball(g,a<0?0xf16c59:0xffaf57,x,3.35,.38,.291,.367,.291);
   for(let k=-1;k<=1;k++)cyl(g,cream,x,3.35+.115*k,.38,.294-Math.abs(k)*.013,.022);
   cyl(g,brass,x,2.885,.38,.045,.27)
  }
 }else{
  for(let j=0;j<21;j++){
   const x=(j/20-.5)*len,y=3.97-.23*sin(pi*j/20);
   if(j<20)box(g,dark,x+len/40,y,.32,len/20+.01,.022,.026);
   const color=[0xff8764,0xffcf68,0x9aebd6,0xe9b7ff][j%4];
   if(design.decor===2){
    if(j%2===0)cyl(g,color,x,y-.143,.32,.197,.29,.026).scale.z=.021
   }else ball(g,glow[j%4],x,y-.077,.32,.075,.094,.075)
  }
 }
 }
 startFloor(w,d,world,camera,latest.floorPlan);
 books(p,-w+1.65,-d+3.08,angle);
 const lounge=group(world);sofa(lounge,0,0,0);merge(lounge);
 addPiece('sofa','sofa',lounge,5.08,-d+2.93,-angle);
 for(const side of [-1,1]){
  const pot=group(world);plant(pot,0,.03,0,side>0?1.39:1.14);merge(pot);
  addPiece(side>0?'right':'left','plant',pot,side*(w-.74),-d+(side>0?3.77:4.55),0)
 }
 for(const id of ['cat','globe','cup'])collectible(id);
 for(const [id,spec] of Object.entries(latest.objects||{})){
  const node=group(world),item=furnishing(spec);
  const size=item.userData.size;
  node.add(item);shade(node,0,0,size.x*1.5,size.z*1.5);
  const part=addPiece(id,'souvenir',node,0,0,0,null,spec.name,clearance(size,spec));
  Object.assign(part,{item,spec,radius:motionRadius(spec,size)})
 }
 for(let i of [-1,1]){
 plant(p,i*2.46,.04,d-.26,.9);
 box(p,wood,i*1.84,.36,d-.15,.32,.77,.35,.032);
 box(p,glow[1],i*1.84,.95,d-.15,.3,.44,.29,.035);
 cyl(p,dark,i*1.84,1.21,d-.15,.031,.18,9);
 }
 for(let j=0;j<2;j++)box(p,honey,0,-.12-j*.2,d+.22+j*.38,3.22,.23,.62,.075);
 let bar=group(p,w-1.38,0,1.87,-.76);
 box(bar,wood,0,.54,0,1.93,1.07,.81,.1);box(bar,honey,0,1.07,0,2.11,.122,.94,.053);
 box(bar,0x38665e,.35,1.49,0,.76,.73,.66,.115);
 box(bar,dark,.35,1.49,.31,.59,.42,.19,.023);cup(bar,.34,1.18,.45,cream);cup(bar,-.37,1.14,0);plant(bar,-.79,1.14,.07,.53);
 const coords=count<=3?[[-2.5,-d+3.75,2.61],[-4.2,-d+7.83,.61],[3.72,-d+7.54,-.55]]:[];
 if(count>3)for(let j=0;j<rows;j++)for(let k=-1;k<=1;k++)coords.push([k*5.16,-d+7.28+j*4.5,pi+k*.095]);
 coords.slice(0,count).forEach(([x,z,r],i)=>{
  const base=group(world),seat=desk(base,0,0,0,i,staff[i]);
  merge(base);seats.push(seat);
  addPiece('desk'+staff[i].id,'desk',base,x,z,r,seat,'โต๊ะ '+staff[i].name)
 });
 fixture(bar);finishFloor(reachable);
 for(let j=0;j<=count;j++)rest.push({x:j===0?.56:j%2?4.78: -5.5,z:j===0?1.12:j%2?-d+3.52: -d+4.55,r:j%2?-.31:.61});
 merge(p,false);resize()
}
function resize(){
 const {clientWidth:w,clientHeight:h}=document.getElementById('office');
 if(!w||!h||!roomW)return;
 let ratio=w/h;
 render.setSize(w,h,false);
 let height=Math.max((roomW*2+.97)/ratio,(depth*2*.538+4.67)*1.121);
 camera.left=-height*ratio/2;camera.right=height*ratio/2;camera.top=height/2;camera.bottom=-height/2;
 camera.updateProjectionMatrix()
}
new ResizeObserver(resize).observe(document.getElementById('office'));
// Path points are expressed in floor coordinates, independent of camera and job progress.
function passable(x,z){
 if(Math.abs(x)>roomW-.53||z>depth+.12||z< -depth+1.12+Math.abs(x)*2.92/roomW)return false;
 if(z>depth-2.8&&Math.abs(x)>roomW-(z-depth+2.8)*roomW*.42/2.8-.31)return false;
 if(blocked(x,z))return false;
 if(x>roomW-2.46&&Math.abs(z-1.87)<.79)return false;
 if(x<-roomW+3.62&&z<-depth+3.63)return false;
 for(const d of seats){
  const dx=x-d.cx,dz=z-d.cz,rx=dx*cos(d.r)-dz*sin(d.r),rz=dx*sin(d.r)+dz*cos(d.r);
  if(Math.abs(rx)<1.48&&rz>-.3&&rz<1.45)return false
 }
 return true
}
function walkingLane(x,z){
 if(!passable(x,z)||x>roomW-3.06&&Math.abs(z-1.87)<1.75)return false;
 for(const d of seats){
  const dx=x-d.cx,dz=z-d.cz,rx=Math.abs(dx*cos(d.r)-dz*sin(d.r)),rz=dx*sin(d.r)+dz*cos(d.r);
  if(rx<1.91&&rz>-.6&&rz<1.82||rx<1.12&&rz> -1.81&&rz<-.4)return false
 }
 return true
}
function route(pos,dest,strict=false){
 const furniture=stations();
 const neighbors=people.filter(a=>a.node.visible&&a.node.position!==pos).map(a=>a.node.position);
 const cell=.25,key=(x,z)=>x*65536+z;
 const start={x:Math.round(pos.x/cell),z:Math.round(Math.min(pos.z,depth-.16)/cell),cost:0};
 const tx=dest.x/cell,tz=dest.z/cell,open=[start],seen=new Set();
 let best=start,min=Infinity;
 while(open.length&&seen.size<4800){
  let b=0;
  for(let i=1;i<open.length;i++)if(open[i].f<open[b].f)b=i;
  let n=open[b];open[b]=open[open.length-1];open.pop();
  let nd=Math.hypot(n.x-tx,n.z-tz);
  if(nd<min){min=nd;best=n}
  if(nd<1.4)break;
  for(let i=-1;i<=1;i++)for(let j=-1;j<=1;j++){
   let x=n.x+i,z=n.z+j,k=key(x,z);
   if((!i&&!j)||seen.has(k))continue;
   seen.add(k);
   if(!walkingLane(x*cell,z*cell))continue;
   let cost=n.cost+Math.hypot(i,j);
   for(const p of furniture){
    const gap=Math.hypot(x*cell-p.position[0],z*cell-p.position[1])-Math.max(...p.extent);
    if(gap<.71)cost+=12*(.71-gap)
   }
   for(const p of neighbors){
    const gap=Math.hypot(x*cell-p.x,z*cell-p.z);
    if(gap<1.6)cost+=8*(1.6-gap)
   }
   open.push({x,z,cost,previous:n,f:cost+1.15*Math.hypot(x-tx,z-tz)})
  }
 }
 if(strict&&min>=1.4)return null;
 const path=[dest];
 for(let n=best;n.previous;n=n.previous)path.push({x:n.x*cell,z:n.z*cell});
 return path.reverse()
}
function sideDoor(d,dir){
 return {x:d.x+dir*1.23*cos(d.r)+.055*sin(d.r),z:d.z-dir*1.23*sin(d.r)+.055*cos(d.r),r:d.r}
}
function chairRoute(pos,d){
 const options=[];
 for(const dir of [1,-1]){
  const gate=sideDoor(d,dir);
  if(!walkingLane(gate.x,gate.z))continue;
  const path=route(pos,gate,true);
  if(path)options.push({gate,path})
 }
 const chosen=options.sort((a,b)=>a.path.length-b.path.length)[0];
 const gate=chosen?.gate||sideDoor(d,1);
 return [...(chosen?.path||route(pos,gate)),{...d,lower:true,gate}]
}
// An interaction owns a single station until work resumes or the employee leaves.
const verbs={sit:'นั่งพัก',read:'เลือกหนังสือ',water:'รดน้ำ',drink:'ชงเครื่องดื่ม',light:'เปิดไฟ',admire:'ชมผลงาน'};
const warm=new T.PointLight(0xffbc63,0,4.2,1.5);
scene.add(warm);
function illuminate(item){
 if(!item)return;
 if(item.material.userData.roomOnly){item.material.emissiveIntensity=.48;return}
 item.material=item.material.clone();
 item.material.userData.roomOnly=true;
 item.material.emissive.set(0xffb04b);item.material.emissiveIntensity=.48
}
export function findSpace(spec){
 const test=furnishing(spec),size=test.userData.size;
 test.traverse(o=>{o.geometry?.dispose();if(o.material?.userData.roomOnly)o.material.dispose()});
 return planSpot(spec,size,reachable,people.map(a=>a.node.position),test)
}
// One flood fill checks the proposed front, all work desks and other accessible furniture.
function reachable(front,others,aisle=false){
  const start={x:0,z:depth-.4};
  if([front,...others].some(p=>p&&!walkingLane(p.x,p.z)))return false;
  // When widening an aisle, check the actual side entrances used by
  // chairRoute. A free seat with both approaches sealed is not reachable.
  const targets=[front,...others].filter(Boolean).map(p=>[p]);
  for(const seat of seats){
   targets.push(aisle?[sideDoor(seat,1),sideDoor(seat,-1)].filter(p=>walkingLane(p.x,p.z)):[seat])
  }
  const queue=[[0,Math.round(start.z*4)]],seen=new Set();
  for(let i=0;i<queue.length;i++){
   const [x,z]=queue[i];
   for(let j=targets.length-1;j>=0;j--){
    if(targets[j].some(p=>(x-p.x*4)**2+(z-p.z*4)**2<1.95))targets.splice(j,1)
   }
   if(!targets.length)return true;
   for(const [a,b] of [[x+1,z],[x-1,z],[x,z+1],[x,z-1]]){
    const key=a*65536+b;if(seen.has(key))continue;
    seen.add(key);
    if((aisle?walkingLane:passable)(a/4,b/4))queue.push([a,b])
   }
  }
  return false
}
export function sampleMotion(spec,actor){
 const preview=new T.Group(),item=furnishing(spec);
 const avatar=Number(actor?.avatar)||0,look=Number(actor?.look)||0;
 const signature=people.find(p=>p.name===actor?.name)?.signature;
 const rig=person(preview,avatar,look,'',true,signature?JSON.parse(signature):null);
 const sit=seated(spec),size=item.userData.size;
 const angle=accessAngles(item,spec)[0];
 const gap=sit?0:standOff(motionRadius(spec,size),angle);
 preview.add(item);
 item.position.x=-gap/2;rig.node.position.set(gap/2,0,0);
 if(!sit)item.rotation.y=pi/2-angle;
 rig.node.rotation.y=sit?0:-pi/2;
 const width=Math.max(2.3,gap+size.x/2+.7);
 preview.scale.setScalar(Math.min(.937,3.05/width,2.51/size.y));
 preview.userData.size=new V(width,2.28,2);
 const start=performance.now()/1000;
 preview.userData.play=t=>{
  relax(rig);
  rig.eyes.forEach(o=>o.scale.y=t%4.4<.115?.096:1);
  guardedPose(rig,item,spec.motion,(t-start)%duration(spec.motion))
 };
 return preview
}
function outing(a,i,t,working){
 if(a.visit&&(working||editing()||preview||t>a.visit.until)){
  const {part,use,started}=a.visit;
  if(started&&use==='light'){part.item.material.emissiveIntensity=0;warm.intensity=0}
  if(started&&use==='motion')resetJoint(part.item);
  if(started&&use==='water')part.item.scale.y=1
 }
 if(working||editing()||preview){
  a.visit=null;a.nextVisit=t+2;return null
 }
 if(a.visit&&t>a.visit.until){
  a.visit=null;a.nextVisit=t+12
 }
 if(!a.visit&&t>=(a.nextVisit||0)){
  a.nextVisit=t+5;
  const options=stations().filter(p=>!people.some(b=>b.visit?.part===p));
  options.sort((p,q)=>Number(q.spec.designer===a.name)-Number(p.spec.designer===a.name));
  for(let n=0;n<options.length;n++){
   const part=options[((a.visits||0)+n)%options.length],use=part.spec.use;
   const angles=accessAngles(part.item,part.spec,part.node.rotation.y);
   let front,path;
   for(const angle of angles){
    front=approach(part,angle);
    if(!passable(front.x,front.z)||people.some(b=>b!==a&&b.visit&&Math.hypot(b.visit.dest.x-front.x,b.visit.dest.z-front.z)<.98))continue;
    const staging={x:front.x-.58*sin(front.r),z:front.z-.58*cos(front.r)};
    path=walkingLane(staging.x,staging.z)?route(a.node.position,staging,true):null;
    if(path)path.push(front);
    else path=route(a.node.position,front,true);
    if(path)break
   }
   if(!path)continue;
   const dest=seated(part.spec)?{x:part.position[0],z:part.position[1],r:part.node.rotation.y}:front;
   if(seated(part.spec))path.push({...dest,lower:true,stool:true,gate:{...front,r:dest.r}});
   a.path=path;a.goal={...dest};a.visits=(a.visits||0)+1;
   a.visit={part,use,front,dest,until:t+26};
   break
  }
 }
 return a.visit
}
function interact(a,visit,moving,t,trace){
 const use=visit&&!moving?visit.use:'';
 const elapsed=use?t-(visit.arrival??=t):0;
 if(use&&!visit.started){
  visit.started=true;visit.until=t+(use==='motion'?duration(visit.part.spec.motion):10);
  if(use==='light'){
   illuminate(visit.part.item);
   warm.position.set(visit.dest.x,visit.part.item.userData.size.y*.8,visit.dest.z);
   warm.intensity=2.1
  }
 }
 const label=a.label;
 if((label.dataset.use||'')!==use){
  if(use){
   label.dataset.use=use;label.dataset.furniture=visit.part.id;
   label.title=visit.part.spec.name
  }else{
   delete label.dataset.use;delete label.dataset.furniture;delete label.dataset.frame;label.title=''
  }
 }
 const reading=use==='read'&&elapsed>1;
 const pouring=use==='water'&&elapsed>.45;
 const sipping=use==='drink'&&elapsed>1.1;
 a.mug.visible=sipping;a.can.visible=pouring;
 if(pouring){
  visit.part.item.scale.y=1+.045*Math.min(1,elapsed/2)*Math.abs(sin(elapsed*2));
  a.can.rotation.x=.22+.12*sin(elapsed*3);
  a.drops.forEach((drop,j)=>{
   const f=(elapsed*1.6+j/5)%1;
   drop.position.set(.15+.035*sin(j*4),1.38-f*.7,.92+f*.18)
  })
 }
 a.drops.forEach(drop=>drop.visible=pouring);
 if(sipping){
  const up=.5+.5*sin(elapsed*2.1);
  a.mug.position.set(.16,.16+up*.34,.64-up*.1);
  a.mug.rotation.x=-up*.45
 }
 if(use==='motion'){
  const clip=visit.part.spec.motion;
  // Settle on the rehearsed transform before the first reach.
  if(clip.review){
   a.node.position.set(visit.dest.x,0,visit.dest.z);
   a.node.rotation.y=visit.dest.r
  }
  label.dataset.frame=guardedPose(a,visit.part.item,clip,elapsed,()=>trace.push(capturePose(a)));
  if(visit.part.item.userData.guard.blocked){
   visit.until=t;
   label.textContent=a.name+' · ลองใช้และแก้ท่าในโรงประดิษฐ์';
   return
  }
  if(t>a.until){
   const text=a.name+' · '+clip.action;
   if(label.textContent!==text)label.textContent=text
  }
  return
 }
 if(use&&use!=='sit'){
  a.head.rotation.x=reading?.29:pouring?.27:.13+.07*sin(t*2);
  a.arms.forEach((arm,j)=>{
   if(reading)arm.rotation.x=-1.22+.04*sin(t*3+j);
   else if(sipping)arm.rotation.x=-1.24-.45*(1+sin(elapsed*2.1));
   else if(pouring)arm.rotation.x=-1.54+.09*sin(t*3);
   else if(use==='admire')arm.rotation.x=-.39+.18*sin(t*2+j);
   else if(elapsed<1.2)arm.rotation.x=-1.38*sin(elapsed*2.55);
   else arm.rotation.x=-.34;
   if(reading||sipping||pouring)arm.rotation.z=(1-2*j)*.18
  })
 }
 if(use&&t>a.until){
  const phrase=reading?'อ่านหนังสือ':sipping?'จิบเครื่องดื่ม':use==='light'&&elapsed>1.5?'พักใต้แสงไฟ':verbs[use];
  const text=a.name+' · '+phrase;
  if(label.textContent!==text)label.textContent=text
 }
}
function disposeOne(a){resetJoint(a.visit?.part.item);a.node.removeFromParent();a.label.remove()}
function atWork(d,ticket){
 if(!d||d.activity===ticket?.phase)return;
 d.activity=ticket?.phase;
 const c=d.screen.map.image.getContext('2d');
 if(!ticket)c.drawImage(screenMat.map.image,0,0);
 else{
  c.fillStyle='#183c40';c.fillRect(0,0,320,180);
  c.fillStyle='#447672';c.fillRect(0,0,320,28);
  for(let j=0;j<3;j++){
   c.fillStyle=['#ffab78','#ffdc84','#b5df92'][j];
   c.beginPath();c.arc(16+j*15,14,5,0,2*pi);c.fill()
  }
  c.fillStyle='#fff6d1';c.font='bold 24px Anuphan';c.fillText(ticket.phase,16,63,278);
  const colors=['#ecbe6c','#99d6bd','#b8ccd0'];
  for(let j=0;j<5;j++){c.fillStyle=colors[(ticket.job+j)%3];c.fillRect(18+(j%3)*15,78+17*j,95+(ticket.step*54+j*47)%127,7)}
 }
 d.screen.map.needsUpdate=true
}
let preview=null,latest;
export function rebuild(){decor='';sync(latest)}
export function previewRoom(value){preview=value;if(latest)sync(latest)}
export function sync(state){
 latest=state;
 const all=state.people;
 nameOffice(state.prefs.office||'');
 focus=state.focus;
 const choice=preview||state.roomStyle||roomPreset(0);
 const styles=JSON.stringify([choice,layoutKey(state),Object.entries(state.objects||{}).map(([id,item])=>[id,item.size,item.parts,item.use,item.motion]),state.deskArt,state.people.map(p=>[p.id,deskStyle(p,state.dressModes?.[p.id])])]);
 if(num!==all.length||styles!==decor){
   traffic.reset();passage.reset();setTheme(choice);nameOffice(officeName,true);
   decor=styles;room(all.length,state.people);num=all.length;
   people.splice(num).forEach(disposeOne);
   warm.intensity=0;
   for(const a of people){world.add(a.node);a.goal=a.visit=a.exit=null;a.nextVisit=0;a.visits=0}
 }
 all.forEach((agent,i)=>{
 let a=people[i];
 const avatar=agent.avatar===''||agent.avatar==null?i+1:Number(agent.avatar);
 const traits=dress(state.dressModes?.[agent.id],agent.id,agent.skill,{...outfit(avatar,agent.look),...state.wardrobe?.[agent.id],look:Number(agent.look)}),signature=JSON.stringify(traits);
 if(!a||a.i!==avatar||a.name!==agent.name||a.look!=traits.look||a.signature!==signature){
 let previous=a?.node.position.clone();
 if(a)disposeOne(a);
 a=people[i]=person(world,avatar,traits.look,agent.name,false,traits);
 a.signature=signature;
 if(previous)a.node.position.copy(previous);
 else a.node.position.set((i%3-1)*1.58,0,depth-.6-Math.floor(i/3)*1.38)
 }
 const task=state.crew?.find(t=>t.actor===agent.name);
 a.work=task||state.jobs.find(j=>j.staff===agent.name&&j.state==='run'&&!state.crew?.some(t=>t.job===j.id))||(!state.crew&&state.helpers?.includes(agent.name));
 a.label.classList.toggle('working',!!task);
 a.label.classList.toggle('crowded',all.length>8);
 a.label.dataset.activity=task?task.phase+' · '+task.job:'';
 atWork(seats[i],task);
 a.queued=state.jobs.some(j=>j.staff===agent.name&&j.state==='queue');
 a.likesBooks=agent.skill?.includes('อ่าน');
 a.more=state.people.length;
 })
}
export function speak(name,words){
 const a=people.find(x=>x.name===name)||people[0];if(!a)return;
 // With a large group several replies can arrive in one render frame.
 // Keep the latest bubble legible. Activity and names stay on each desk.
 if(people.length>3)for(const b of people){
  if(b===a||!b.until)continue;
  b.until=0;
  b.label.classList.remove('talk');b.label.textContent=b.name
 }
 a.until=performance.now()/1000+5;
 a.label.textContent=words.slice(0,72);a.label.classList.add('talk')
}
export function board(data){redraw(data)}
export function zoom(value,who){near=value;focus=who}
let today=dayNumber();
setInterval(()=>{if(today!==dayNumber()&&latest){today=dayNumber();sync(latest)}},30000);
let last=0;
const tmp=new V(),traffic=new Traffic(),passage=new Passage();
function entry(a,k){
 if(k>=144)return null;
 const x=(k%7-3)*1.35,z=depth-.8-Math.floor(k/7)*1.36;
 if(z< -depth+1)return null;
 return {x,z}
}
function tick(ms){
 requestAnimationFrame(tick);
 if(!world||document.hidden||ms-last<32)return;
 const dt=Math.min((ms-last)/1000,.08),t=ms/1000;last=ms;
 let f=people.find(a=>a.name===focus)||people[0];
 tmp.set(0,1.58,0);
 if(near&&f&&!editing())tmp.copy(f.node.position).y=1.26;
 focusPoint.lerp(tmp,1-Math.exp(-dt*5));
 camera.position.copy(focusPoint).add(new V(0,14,22));camera.lookAt(focusPoint);
 camera.zoom+=((near&&!editing()?Math.min(4,(camera.top*2)/4.8):1)-camera.zoom)*(1-Math.exp(-dt*5));
 camera.updateProjectionMatrix();camera.updateMatrixWorld();
 if(editing()){traffic.reset();passage.reset()}
 traffic.begin(people,obstacles(),entry);
 if(!editing())passage.update(people,walkingLane,t);
 people.forEach((a,i)=>{
 if(!a.node.visible){a.label.style.visibility='hidden';return}
 const previousSit=a.pose,previousPhase=a.phase;
 let dest,seat=false;
 const cycle=Math.floor((t+i*4.8)/14)%4,working=a.work||a.queued;
 const visit=outing(a,i,t,working);
 if(working){dest=seats[i];seat=true}
 else if(visit){dest=visit.dest;seat=seated(visit.part.spec)}
 else if(cycle===1&&i===0){dest=couch();seat=true}
 else if(cycle===2&&i===1)dest={x:roomW-2.13,z:2.69,r:2.29}
 else if(i===0&&cycle===3)dest={x:.45,z:1,r:-.51};
 else dest={x:(i%5-2)*1.51,z:depth-1.38-Math.floor(i/5)*1.07,r:.27*sin(i)};
 if(!seat&&!passable(dest.x,dest.z)){
  const [ox,oz]=[dest.x,dest.z];
  for(let k=1;k<=144;k++){
   const radius=.32*Math.sqrt(k),x=ox+radius*cos(k*2.4),z=oz+radius*sin(k*2.4);
   if(passable(x,z)){dest={x,z,r:dest.r};break}
  }
 }
 let pos=a.node.position;
 if(!a.goal||a.goal.x!==dest.x||a.goal.z!==dest.z){
    const exit=a.exit;
    let path;
    if(working)path=chairRoute(exit||pos,dest);
    else if(seat){
     const stool=!!visit;
     const gate=stool?{...visit.front,r:dest.r}:{x:dest.x+.48*sin(dest.r),z:dest.z+.48*cos(dest.r),r:dest.r};
     path=[...route(exit||pos,gate),{...dest,lower:true,stool,lounge:!stool,gate}]
    }else path=route(exit||pos,dest);
    const leave=exit?.lower?[exit,{...exit,lower:false,rise:true}]:[exit];
    a.path=exit?[...leave,...path]:path;a.exit=null;a.goal={x:dest.x,z:dest.z}
 }
 while(a.path.length>1&&(!a.path[0].rise||a.pose<.012)&&Math.hypot(a.path[0].x-pos.x,a.path[0].z-pos.z)<.087)a.path.shift();
 const guide=a.path[0].lower||a.path[0].rise?null:passage.guide(a);
 const point=guide?.point||a.path[0],lower=point.lower;
 let dx=point.x-pos.x,dz=point.z-pos.z,dist=Math.hypot(dx,dz);
 const moving=!!guide?.point||dist>.045||a.path.length>1;
 if(lower&&!point.leaving)a.exit={...point.gate,lower:true,leaving:true,stool:point.stool,lounge:point.lounge};
 const taskLight=seats[i].deskLight;
 if(taskLight){
  if(working&&!moving)illuminate(taskLight);
  else if(taskLight.material.userData.roomOnly)taskLight.material.emissiveIntensity=0
 }
 const dodge=moving&&!point.rise&&!lower&&dist>.001?traffic.steer(a,dx/dist,dz/dist,guide?.ignore):0;
 if(dodge){
  const du=dx-dodge*dz*1.52,dv=dz+dodge*dx*1.52;
  const norm=dist/Math.hypot(du,dv);
  dx=du*norm;dz=dv*norm
 }
 let angle=lower||point.rise?point.r:moving?Math.atan2(dx,dz):dest.r;
 if(visit&&!lower&&Math.hypot(pos.x-dest.x,pos.z-dest.z)<.68)angle=dest.r;
 if(!moving&&!working){
  if(!visit&&a.until>t)angle=.2;
  if(visit&&t-visit.arrival>1.25&&['read','drink','light','admire'].includes(visit.use))angle=sin(dest.r)*.56
 }
 let da=angle-a.node.rotation.y;
 a.node.rotation.y+=T.MathUtils.clamp(Math.atan2(sin(da),cos(da))*Math.min(1,dt*8),-dt*5,dt*5);
 const aligned=Math.abs(Math.atan2(sin(da),cos(da)))<.04;
 if(moving&&dist>0&&(!lower||aligned&&a.pose>.994)){
 const speed=guide?.speed??1;
 a.pace=(a.pace??1)+(speed-(a.pace??1))*Math.min(1,dt*7);
 let step=Math.min(dt*(lower?1.28:1.83)*a.pace,dist);
 pos.x+=dx*step/dist;pos.z+=dz*step/dist;a.phase+=step*5.4
 }
 a.pose+=((lower?(aligned||point.leaving?1:0):seat&&!moving?1:0)-a.pose)*Math.min(1,dt*(point.rise||lower?3.2:6));
 relax(a);
 let wave=moving&&!lower&&!point.rise?sin(a.phase):0,sit=a.pose;
 a.body.position.z=point.stool?.245*sit:0;
 a.body.position.y=.902+(point.lounge?.123:point.stool?-.03:-.102)*sit+.036*Math.abs(wave)+.011*sin(t*2.8+i);
 a.body.rotation.x=sit*.05;
 a.book.visible=!moving&&!working&&(visit?visit.use==='read'&&t-visit.arrival>1:a.likesBooks||cycle===3);
 a.head.rotation.y=.14*sin(t*1.35+i);a.head.rotation.x=.08*sin(t+i)+.09*sit;
 a.legs.forEach((leg,j)=>{
 let swing=(1-2*j)*wave;
 leg.rotation.x=-sit*1.62+swing*.58;leg.userData.knee.rotation.x=sit*1.57+Math.max(0,-swing)*.48;
 a.arms[j].rotation.x=-swing*.54-(a.book.visible?1.21:(working?1.27:.75)*sit)+sin(t*(working?11:2.1)+j+i)*.072;
 a.arms[j].rotation.z=(2*j-1)*.115;
 });
 a.eyes.forEach(o=>o.scale.y=(t+i*.45)%4.4<.115?.096:1);
 let label=a.label;
 if(t>a.until){
 label.classList.remove('talk');
 if((!visit||moving)&&label.textContent!==a.name)label.textContent=a.name
 }
 const trace=[];
 const using=!moving&&visit?.use==='motion';
 const entering=using&&!visit.started;
 const mechanism=using?capturePose({node:visit.part.item}):null;
 interact(a,visit,moving,t,trace);
 const action=traffic.resolve(a,{moving,using,entering,trace,dt,goal:a.path[0],walkable:passable});
 label.dataset.avoid=action==='clear'&&dodge?'steer':action;
 if(action==='wait'||action==='yield'){
  a.pose=previousSit;a.phase=previousPhase;
  if(using){
   restorePose(mechanism);rollbackGuard(visit.part.item);
   if(entering){visit.started=false;visit.arrival=null}
   else visit.arrival+=dt
  }
 }
 if(moving&&!editing()&&!preview&&!lower&&!point.rise&&!guide?.point)observeWalk(a,action,a.path[0],t,dt,people,walkingLane,!!guide);
 const words=t>a.until&&passage.words(a,t);
 if(words){label.textContent=words;label.classList.add('talk')}
 label.classList.toggle('passing',!!words);
 let q=tmp.copy(pos);q.y=2.83-sit*.12;q.project(camera);
 label.style.left=(q.x+1)*50+'%';label.style.top=(1-q.y)*50+'%';
 label.style.visibility=Math.abs(q.x)<.96&&Math.abs(q.y)<.91?'visible':'hidden';
 });
 lightFrame(ms,sun,fill,hemisphere,lamps,themes[design.theme][11]);
 render.render(scene,camera);
 if(hero)drawHero(t)
}
requestAnimationFrame(tick)


// The creator uses the same rig, materials and clothes as the live room.
let portrait,portraitStage,portraitCamera,hero;
export function previewPerson(avatar,look,traits){
 if(hero){hero.node.removeFromParent();hero=null}
 if(avatar==null)return;
 if(!portrait){
  portrait=new T.WebGLRenderer({canvas:document.getElementById('portrait'),antialias:true,alpha:true,powerPreference:'low-power'});
  portrait.setSize(384,420,false);
  portraitStage=new T.Scene();
  portraitCamera=new T.OrthographicCamera(-1.38,1.38,1.51,-1.51,.1,30);
  portraitCamera.position.set(.55,1.97,8);
  portraitCamera.lookAt(0,1.29,0);
  portraitStage.add(new T.HemisphereLight(0xfffbeb,0xffdfbd,1.92));
  const key=new T.DirectionalLight(0xfff1dc,2.45);
  key.position.set(-2,4,5);portraitStage.add(key);
  cyl(portraitStage,0xe1b37b,0,-.054,0,.99,.135);
 }
 hero=person(portraitStage,Number(avatar),Number(look),'',true,traits);
 hero.node.position.set(0,.025,0)
}
function drawHero(t){
 hero.node.rotation.y=.28*Math.sin(t*.89);
 hero.head.rotation.z=.045*Math.sin(t*1.75);
 hero.body.position.y=.91+.018*Math.sin(t*2.3);
 hero.eyes.forEach(eye=>eye.scale.y=t%4.3<.13?.1:1);
 hero.arms[1].rotation.z=.28+.09*Math.cos(t*2);
 hero.arms[0].rotation.z=-.24;
 portrait.render(portraitStage,portraitCamera)
}
