import {scenery} from './styles.js';
const $=id=>document.getElementById(id);
let saved,temporary,report,post,lastQuery=0,lastClock=0,pane,view,stamp='',lastPaint=-1;
const defaults={light:'auto',rain:'off',station:'VTBS'};
const choice=()=>temporary||saved||defaults;
export function climateState(state,send){
 post=send;
 const next={...defaults,...state.atmosphere};
 if(next.station!==saved?.station||next.rain!==saved?.rain){report=null;lastQuery=0}
 saved=next;query()
}
function query(){
 if(!saved||saved.rain!=='live'||Date.now()-lastQuery<1200000)return;
 lastQuery=Date.now();post('weather')
}
setInterval(query,60000);
function summary(){
 const s=choice();
 const current=report?.station===s.station&&Date.now()/1000-report?.observed<7200;
 return s.rain!=='live'?'':current?(report.raining?'มีฝน':'ไม่มีรายงานฝน')+' · '+s.station+' '+new Date(report.observed*1000).toLocaleTimeString('th-TH',{hour:'2-digit',minute:'2-digit'}):
  report?.error||'รอข้อมูลสถานีหลังบันทึก'
}
export function weather(data){
 if(data.station===saved?.station){report=data;$('stationStatus').textContent=summary();lastClock=0}
}
function read(){
 temporary={light:$('lightMode').value,rain:$('rainMode').value,station:$('station').value.trim().toUpperCase()};
 $('liveStation').hidden=temporary.rain!=='live';$('stationStatus').textContent=summary();lastClock=0
}
export function openClimate(){
 const s=saved||defaults;
 $('lightMode').value=s.light;$('rainMode').value=s.rain;$('station').value=s.station;
 $('prefs').close();document.body.classList.add('creating','forecasting');
 $('skyPanel').showModal();read()
}
function finish(){
 temporary=null;lastClock=0;$('skyPanel').close();document.body.classList.remove('creating','forecasting');$('prefs').showModal()
}
export function skySaved(ok){
 $('saveSky').disabled=false;
 if(ok)finish();else $('stationStatus').textContent='ตรวจรหัสสถานี 4 ตัวอักษร'
}
export function initClimate(){
 for(const id of ['lightMode','rainMode','station'])$(id).oninput=read;
 $('skyPanel').oncancel=e=>{e.preventDefault();finish()};
 $('closeSky').onclick=finish;
 $('saveSky').onclick=()=>{
  read();
  if(temporary.rain!=='live')temporary.station=saved?.station||defaults.station;
  if(!/^[A-Z]{4}$/.test(temporary.station)){$('stationStatus').textContent='ใส่รหัสสถานี 4 ตัวอักษร เช่น VTBS';return}
  $('saveSky').disabled=true;post('skySave',{data:temporary})
 }
}
export function windowPane(material,kind){pane=material;view=kind;stamp='';lastClock=0}
const anchors=[[0,0,0],[5,0,0],[6,.51,1],[8,1,.18],[11,1,0],[16,1,0],[18,.53,1],[19.5,0,0],[24,0,0]];
function phase(s){
 const d=new Date();
 const h=({dawn:6,day:12,sunset:18,night:22})[s.light]??d.getHours()+d.getMinutes()/60;
 const i=anchors.findIndex(p=>p[0]>h),a=anchors[i-1],b=anchors[i],f=(h-a[0])/(b[0]-a[0]);
 return [a[1]+f*(b[1]-a[1]),a[2]+f*(b[2]-a[2]),h]
}
let rain=false,day=1,orange=0;
export function lightFrame(ms,sun,fill,hemisphere,lamps,base){
 if(!pane)return;
 if(!lastClock||ms-lastClock>10000){
  lastClock=ms;
  const s=choice();
  let h;[day,orange,h]=phase(s);
  rain=s.rain==='on'||(s.rain==='live'&&report?.station===s.station&&report.raining&&Date.now()/1000-report.observed<7200);
  sun.intensity=(.51+day*1.74)*(rain?.6:1);
  sun.position.set(Math.max(-8,Math.min(8,h-12)),7+day*3,-3);
  sun.color.setHex(base);
  sun.color.r*=.48+.52*day+.51*orange;
  sun.color.g*=.67+.33*day-.12*orange;
  sun.color.b*=1.46-.46*day-.62*orange;
  fill.color.setHex(day<.3?0xffdaaf:0xfff4e9);fill.intensity=1.05;
  hemisphere.color.setHex(0xffeee0);hemisphere.color.r*=.43+.57*day;hemisphere.color.g*=.55+.45*day;
  hemisphere.intensity=1.27+.63*day;
  lamps.intensity=(1-day)*16+(rain?5:0);
  const dark=(1-day)*.52+(rain?.11:0);
  document.body.style.setProperty('--dusk',dark);
  if($('skyPanel')?.open)$('stationStatus').textContent=summary()
 }
 const key=[view,day,orange,rain].join();
 if(stamp===key&&(!rain||ms-lastPaint<80))return;
 stamp=key;lastPaint=ms;
 const c=pane.map.image.getContext('2d');
 scenery(c,view);
 c.fillStyle='rgba(29,27,82,'+((1-day)*.73)+')';c.fillRect(0,0,640,320);
 c.fillStyle='rgba(255,121,43,'+(orange*.38)+')';c.fillRect(0,0,640,320);
 if(day<.33&&view<4){
  c.fillStyle='#fff3c4';c.beginPath();c.arc(410,74,32,0,Math.PI*2);c.fill();
  for(let i=1;i<=50;i++)c.fillRect(i*181%640,i*i%143,2.6,2.6)
 }
 if(rain){
  c.fillStyle='#243e6566';c.fillRect(0,0,640,320);
  for(let i=1;i<120;i++){
   const y=(i*137+ms*(.33+i%6*.068))%360-25,x=(i*181)%710-y*.19;
   c.strokeStyle=i%2?'#dcfaffab':'#c1e4ee80';c.lineWidth=1+i%3;
   c.beginPath();c.moveTo(x,y);c.lineTo(x-4,y+12+i%13);c.stroke()
  }
 }
 pane.map.needsUpdate=true
}
