import {sync} from './room.js';
const $=id=>document.getElementById(id);
const fmt=seconds=>seconds>=3600?Math.floor(seconds/3600)+' ชม. '+Math.floor(seconds%3600/60)+' นาที':
 seconds>=60?Math.floor(seconds/60)+' นาที '+Math.floor(seconds%60)+' วิ':
 seconds<1?(seconds>0&&seconds<.001?'< 1':Math.round(1000*seconds))+' มิลลิวินาที':
 (+seconds.toFixed(2)).toLocaleString('th-TH')+' วินาที';
function el(name,cls,text){
 const n=document.createElement(name);
 if(cls)n.className=cls;
 if(text!=null)n.textContent=text;
 return n
}
function clockAt(d,t){
 const date=new Date(d.start+t*1000);
 return date.toLocaleTimeString('th-TH',{hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'})
}
const colors=['#267867','#c16832','#5b69a3','#957638','#b05160','#267495','#754f87'];
const key=(d,event)=>d.company?event.group:event.actor;
const values=(d)=>[...new Set(d.events.map(e=>key(d,e)))].sort((a,b)=>Number(a==='รวมงาน')-Number(b==='รวมงาน')||a.localeCompare(b,'th'));
export function drawTime(box,d){
 const view=el('div','hours');
 const jobs=values(d),people=[...new Set(d.events.map(e=>e.actor))];
 const color=e=>colors[jobs.indexOf(key(d,e))%colors.length];
 const stats=el('div','hourTotals');
 const counts=[
   ['ทำพร้อมกันสูงสุด',d.peak+' คน'],
   [d.company?'ช่วงที่หลายทีมทำพร้อมกัน':'ช่วงที่หลายคนทำพร้อมกัน',fmt(d.company?d.across:d.overlap)],
   ['ตั้งแต่เริ่มถึงช่วงล่าสุด',fmt(d.total)]
 ];
 for(const [title,n] of counts){
   const cell=el('div');cell.append(el('small','',title),el('b','',n));stats.append(cell)
 }
 view.append(stats);
 const row=el('div','hourKey');
 for(const [i,name] of jobs.entries()){
  const label=el('span','',name),dot=el('i');
  dot.style.background=colors[i%colors.length];
  label.prepend(dot);row.append(label)
 }
 view.append(row);
 const chart=el('div','tracks');
 for(const name of people){
   const line=el('div','track'),bar=el('div','trackBed');
   const records=d.events.filter(e=>e.actor===name);
   line.append(el('b','',name),bar);
   for(const e of records){
     const mark=el('span','block '+e.outcome),pct=100/d.total;
     mark.style.setProperty('--color',color(e));
     mark.style.left=(e.start*pct)+'%';
     mark.style.width=((e.finish-e.start)*pct)+'%';
     mark.title=e.group+' · '+name+' · '+e.phase+' · '+fmt(e.finish-e.start);
     mark.setAttribute('aria-label',mark.title);bar.append(mark)
   }
   chart.append(line)
 }
 const ticks=el('div','ticks');
 for(const idx of [0,1,2,3,4]){
  const t=idx*d.total/4;
  ticks.append(el('span','',d.total<10? (Math.round(1000*t)/1000)+' วิ':clockAt(d,t)))
 }
 chart.append(ticks);view.append(chart);
 view.append(el('p','footnote','เวลารวมช่วงรอเครื่องและตรวจงาน'+(d.cut?' · แสดงเฉพาะ 300 ช่วงล่าสุด':'')+
   '  ·  พูดว่า “'+(d.company?'ย้อนดูทุกทีม':'ย้อนดูงานที่ '+d.events[0].job)+'” เพื่อดูในห้อง'));
 const log=el('div','hoursLog');
 for(const e of d.events){
   const row=el('div','hoursRow'),dot=el('i');
   dot.style.background=color(e);
   const part=el('span','hourTask',e.phase);
   const note=({running:'กำลังทำ',blocked:'ติดขัด',interrupted:'หยุดระหว่างทำ'})[e.outcome];
   if(note)part.append(el('small','',note));
   row.append(dot,el('span','stamp',clockAt(d,e.start)),el('b','',e.actor),part,el('span','elapsed',fmt(e.finish-e.start)));
   log.append(row)
 }
 view.append(log);box.append(view)
}
let frame=0,restore=null;
export function replaying(){return !!restore}
export function stopReplay(){
 if(!restore)return;
 cancelAnimationFrame(frame);
 const reset=restore;restore=null;reset()
}
export function replay(data,latest){
 stopReplay();
 if(!latest()||!data.events?.length)return;
 $('preview').close();
 const busy=$('busy'),line=$('line');
 const saved=line.textContent;
 const events=data.events.filter(e=>e.outcome!=='interrupted');
 if(!events.length){line.textContent='ไม่มีช่วงที่บันทึกเวลาจบครบ';return}
 const bounds=[...new Set(events.flatMap(e=>[e.start,e.finish]))].sort((a,b)=>a-b);
 const moments=[];
 let total=0;
 for(let i=0;i<bounds.length-1;i++){
   const start=bounds[i],end=bounds[i+1],current=events.filter(e=>e.start<=start&&e.finish>start);
   if(!current.length)continue;
   const length=end-start;
   const next=total+Math.min(4500,Math.max(current.length>1?2250:690,Math.sqrt(length)*1700));
   moments.push({start,end,current,from:total,to:next});total=next;
 }
 if(!moments.length)return;
 const scale=Math.min(2,Math.max(.08,45000/total));
 const panel=el('div','replayPanel'),label=el('div'),progress=el('div','playTrack'),tick=el('div');
 progress.append(tick);panel.append(label,progress);document.body.append(panel);
 document.body.classList.add('replaying');
 restore=()=>{
  panel.remove();document.body.classList.remove('replaying');
  const state=latest(),crew=state.crew||[];
  sync(state);busy.textContent=crew.length+' คนกำลังทำงาน · '+new Set(crew.map(e=>e.job)).size+' งาน';
  busy.hidden=!crew.length;line.textContent=saved
 };
 const begin=performance.now();let last=-1;
 function play(ms){
  const pos=(ms-begin)/scale;
  const i=moments.findIndex(x=>pos<x.to);
  if(i<0)return stopReplay();
  const {start,end,current,from,to}=moments[i];
  if(i!==last){
    const crew=current.map(e=>({...e,title:e.phase}));
    sync({...latest(),jobs:[],crew,helpers:[]});
    busy.textContent='ย้อนหลัง · '+current.length+' คน';busy.hidden=false;
    line.textContent=current.map(e=>e.actor+' '+e.phase).join('   ·   ').slice(0,142);
    last=i
  }
  const t=start+(end-start)*(pos-from)/(to-from);
  tick.style.width=(100*t/data.total)+'%';
  label.textContent='บันทึกงานจริง   '+clockAt(data,t)+'   ·   ปรับความเร็ว   ·   พูด “กลับห้อง” เพื่อจบ';
  frame=requestAnimationFrame(play)
 }
 frame=requestAnimationFrame(play)
}
