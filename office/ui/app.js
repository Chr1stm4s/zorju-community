import {openMaker,makerEvent,trialView} from './maker.js';
import {initFloor,layoutSaved,editing,requestRepair,applyChoice} from './layout.js';
import {rebuild,findSpace} from './room.js';
import {initClimate,openClimate,climateState,weather,skySaved} from './climate.js';
import {galleryEvent} from './workshop.js';
import {modelEvent,openPicker} from './models.js';
import {creator,restyle,suggestion} from './creator.js';
import {sync,zoom,speak,board} from './room.js';
import {drawTime,replaying,replay,stopReplay} from './activity.js';
import {loadPrefs,collectPrefs} from './preferences.js';
const $=s=>document.getElementById(s),native=window.chrome?.webview;
const send=(op,data={})=>native?.postMessage(JSON.stringify({op,...data}));
let state,first=true,configured=false;
function clock(){$('clock').textContent=new Date().toLocaleTimeString('th-TH',{hour:'2-digit',minute:'2-digit'})}
clock();setInterval(clock,15000);
function prefs(){
 stopReplay();
 if(editing()||$('maker').open||$('skyPanel').open||!state||$('prefs').open||$('welcome').open)return;
 const p=state.prefs;loadPrefs(state,send);
 for(const id of ['owner','intro','roots'])$(id).value=p[id]||'';
 $('officeName').value=p.office||'Zorju';
 $('employees').replaceChildren();
 for(const person of state.people){
  const label=document.createElement('label'),select=document.createElement('select');
  label.textContent=person.name;
  select.dataset.id=person.id;
  select.add(new Option('ใช้สมองเริ่มต้น',''));
  for(const model of state.models)select.add(new Option(model,model));
  if(person.model&&!state.models.includes(person.model))select.add(new Option(person.model+' (ไม่พบ)',person.model));
  select.value=person.model||'';
  const edit=document.createElement('button');edit.type='button';edit.textContent='แต่งตัว';edit.setAttribute('aria-label','แต่งตัวให้ '+person.name);
  edit.onclick=()=>restyle(state,send,person.id);
  const desk=document.createElement('button');desk.type='button';desk.textContent='จัดโต๊ะ';desk.setAttribute('aria-label','จัดโต๊ะให้ '+person.name);
  desk.onclick=()=>openMaker(person.id);
  label.append(select,edit,desk);$('employees').append(label)
 }
 $('model').replaceChildren(...(state.models.length?state.models:['']).map(x=>new Option(x||'ยังไม่ได้เลือก',x)));
 if(p.model&&state.models.includes(p.model))$('model').value=p.model;
 $('install').checked=!!p.install;
 $('talk').checked=p.talk??true;$('mic').checked=p.mic??true;
 $('registered').textContent=state.enrolled?'ลงทะเบียนเสียงแล้ว':'เสียงเจ้าของ';
 $('paths').textContent=state.folder;
 $('prefs').showModal()
}
function close(){send('enroll',{active:false});$('prefs').close()}
initFloor(send,rebuild);initClimate();$('forecast').onclick=openClimate;
$('styleRoom').onclick=()=>restyle(state,send,null);
$('hire').onclick=()=>{close();stopReplay();creator(state,send,true)};
$('settings').onclick=()=>{send('refresh');prefs()};$('close').onclick=close;
$('prefs').oncancel=()=>send('enroll',{active:false});
$('enroll').onclick=()=>send('enroll',{active:true});
$('folder').onclick=()=>send('folder');
$('setup').onsubmit=e=>{
 e.preventDefault();send('configure',{...collectPrefs(),office:$('officeName').value,compute:'local',owner:$('owner').value.trim()||'คุณ',brains:Object.fromEntries([...document.querySelectorAll('#employees select')].map(el=>[el.dataset.id,el.value])),intro:$('intro').value,roots:$('roots').value,install:$('install').checked,model:$('model').value,mic:$('mic').checked,talk:$('talk').checked});close()
};
$('dismiss').onclick=()=>$('preview').close();$('preview').onclose=()=>{if(!$('preview').open)$('content').replaceChildren()};
window.onkeydown=e=>{if(e.ctrlKey&&e.key===','){e.preventDefault();prefs()}};
$('getBrain').onclick=()=>openPicker('library',state.models,$('model').value,send,()=>{});
function canDecorate(offline=false){
 return state?.people.length&&(offline||state.models.length)&&!document.hidden&&!replaying()&&!editing()&&
  !document.querySelector('dialog[open]')&&$('autoDecor').checked
}
setInterval(()=>{if(canDecorate(true)&&!state.decor?.busy)requestRepair(!state.crew?.length&&!state.jobs.some(j=>['queue','run','deferred'].includes(j.state)))},4500);
setInterval(()=>{if(canDecorate())send('decorTick')},45000);
const trials=new Set();
function receive(m){
 if(m.event==='motionAbort'){trials.delete(m.token);return}
 if(m.event==='motionTrial'){
  trials.add(m.token);
  let last=performance.now();
  const alive=frames=>{
   if(!trials.has(m.token))return false;
   if(performance.now()-last>3000){
    send('motionResult',{token:m.token,progress:frames});last=performance.now()
   }
   return true
  };
  import('./rehearsal.js').then(mod=>mod.rehearse(m.item,m.actor,alive)).then(result=>{
   if(!trials.delete(m.token))return;
   send('motionResult',{token:m.token,result});
   trialView(result)
  }).catch(()=>{if(trials.delete(m.token))send('motionResult',{token:m.token})});
  return
 }
 if(m.event==='decorStatus')return makerEvent(m,send);
 if(m.event==='findSpace'){
  if(!canDecorate())return send('decorPlace',{token:m.token,later:true});
  return send('decorPlace',{token:m.token,point:findSpace(m.item)})
 }
 if(m.event==='decorPlaced'){
  if(!replaying())speak(m.name,m.text);
  return
 }
 if(m.event==='state')makerEvent(m,send);
 if(['making','made','makerError','makerSaved','motionProgress'].includes(m.event))return makerEvent(m,send);
 if(m.event==='catalog'||m.event==='download')return modelEvent(m);
 if(m.event==='state'&&$('prefs').open){
  for(const select of document.querySelectorAll('#model,#employees select')){
   const current=select.value;
   if(select.id==='model'&&m.models.length)select.replaceChildren(...m.models.map(x=>new Option(x,x)));
   for(const name of m.models)if(!Array.from(select.options).some(o=>o.value===name))select.add(new Option(name,name));
   if(m.models.includes(current))select.value=current
  }
  if($('library').open)modelEvent(m)
 }
 switch(m.event){
 case 'weather':weather(m);break;
 case 'layoutChoice':applyChoice(m,canDecorate(true));break;
 case 'layoutRepaired':$('line').textContent=m.text;break;
 case 'lifeSaved':if(m.op==='skySave')skySaved(m.ok);else layoutSaved(m.ok);break;
 case 'gallery':galleryEvent(m);break;
 case 'suggestion':suggestion(m);break;
 case 'styled':case 'styleError':creator(m,send);break;
 case 'state':
 state=m;if(replaying())break;
 climateState(state,send);
 sync(state);document.body.classList.add('ready');
 const title=m.prefs.office||(m.people.length?'Zorju':'ออฟฟิศใหม่');
 if(document.title!==title+' · Powered by Zorju'){document.title=title+' · Powered by Zorju';send('title',{title})}
 $('brandName').textContent=title;
 creator(m,send);
 const live=m.crew||[];
 $('busy').hidden=!live.length;
 $('busy').textContent=live.length+' คนกำลังทำงาน · '+new Set(live.map(x=>x.job)).size+' งาน';
 if(first||!$('line').textContent||!configured||!m.prefs.owner){
 $('line').textContent=!m.prefs.owner?'ยินดีต้อนรับ · เริ่มด้วยการตั้งค่าออฟฟิศ':!state.enrolled?'ตั้งค่าเสียงเจ้าของเพื่อเริ่มสั่งงาน':!m.people.length?'ลองพูด “รับพนักงานชื่อมิน”':'ลองเรียก “'+m.people[0].name+'” แล้วบอกสิ่งที่อยากให้ทำ';
 }
 configured=!!m.prefs.owner;
 if(!m.prefs.mic||!m.enrolled)$('listening').textContent=m.enrolled?'ปิดไมค์':'รอลงทะเบียนเสียง';
 else if(!m.people.length)$('line').textContent='ลองพูด “รับพนักงานชื่อมิน”';
 if(m.people.length&&!m.prefs.model&&!state.models.length)$('line').textContent='เปิดการตั้งค่าเพื่อดาวน์โหลดสมองที่เหมาะกับเครื่องนี้';
 if(first&&m.prefs.owner&&m.jobs.some(j=>j.state==='waiting'))$('line').textContent='ทีมมีคำถามค้างอยู่ ลองพูดว่า “ทุกคน มีคำถามอะไร”';
 first=false;break;
 case 'recruited':
 case 'recruitError':
 creator(m,send);
 if(m.event==='recruited'){
  $('line').textContent=!state.models.length?'เปิดการตั้งค่าเพื่อดาวน์โหลดสมองที่เหมาะกับเครื่องนี้':!state.enrolled?'เปิดการตั้งค่าเพื่อลงทะเบียนเสียง แล้วเรียก '+m.name:'เรียก '+m.name+' แล้วบอกงานได้เลย';
  speak(m.name,'สวัสดี เรียกฉันว่า '+m.name)
 }
 break;
 case 'voice':
 $('status').classList.toggle('on',['ready','decoding'].includes(m.mode));
 $('listening').textContent=({enroll:'กำลังเรียนรู้เสียง',ready:'รอฟังเสียงเจ้าของ',decoding:'กำลังฟัง',off:'ปิดไมค์',error:'ตรวจไมโครโฟน'})[m.mode];
 if(m.text){$('line').textContent=m.text;if($('prefs').open)$('enrollText').textContent=m.text}
 break;
 case 'enroll':$('enrollText').textContent=m.text;if(m.done){$('mic').checked=true;$('registered').textContent=m.text;configured=false}break;
 case 'say':
 if(replaying()&&!m.speak)break;
 stopReplay();
 speak(m.name,m.text);$('line').textContent=m.name+' · '+m.text.slice(0,112);
 if(m.speak)send('speech',{text:m.text.slice(0,220)});
 break;
 case 'board':board(m);break;
 case 'clearBoard':board(null);break;
 case 'camera':zoom(m.near,m.name);break;
 case 'settings':prefs();break;
 case 'settingsError':
 if(!$('prefs').open)$('prefs').showModal();
 $('webSettings').open=true;$('settingsError').textContent=m.text;$('settingsError').hidden=false;
 $('settingsError').scrollIntoView({block:'nearest'});break;
 case 'dismiss':stopReplay();$('preview').close();break;
 case 'replay':replay(m.data,()=>state);break;
 case 'endReplay':stopReplay();break;
 case 'preview':{
 stopReplay();
 let box=$('content');box.replaceChildren();$('caption').textContent=m.title;
 if(m.kind==='text')box.textContent=m.body;
 else if(m.kind==='time')drawTime(box,m.body);
 else if(m.kind==='web'){
   const frame=document.createElement('iframe');
   frame.setAttribute('sandbox','');frame.title='ตัวอย่างเว็บไซต์';frame.referrerPolicy='no-referrer';
   frame.srcdoc=m.body;box.append(frame)
 }
 else if(m.kind==='csv'){
   const table=document.createElement('table');
   JSON.parse(m.body).forEach((row,i)=>{
     const tr=table.insertRow();
     row.forEach(value=>{let td=document.createElement(i?'td':'th');td.textContent=value;tr.append(td)})
   });box.append(table)
 }
 else{let el=document.createElement(m.kind==='image'?'img':'video');el.src='data:'+(m.kind==='image'?'image/png':'video/mp4')+';base64,'+m.body;el.controls=true;el.autoplay=!!m.play;box.append(el)}
 if(!$('preview').open)$('preview').showModal();break
 }
 }
}
native?.addEventListener('message',e=>receive(e.data));
sync({prefs:{},people:[],jobs:[]});
send('hello');
