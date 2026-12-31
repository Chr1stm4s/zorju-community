import {browse} from './workshop.js';
import {dress} from './wardrobe.js';
import {openPicker,modelEvent,downloading} from './models.js';
import {nameOffice,previewPerson} from './room.js';
const $=id=>document.getElementById(id);
import {presets,themes,views,floors,decorNames,scenery,outfit,roomPreset,shirts as colors} from './styles.js';
import {previewRoom} from './room.js';
const colorNames=['เขียว','น้ำเงิน','ส้ม','ม่วง','เหลือง','แดง','ฟ้า','ชมพู'];
const dialog=$('welcome');
let page,initial,avatar,look,model,send,state,pending=false,seenBrains;
let edit=false,personId,room,costume,original,serial=0;
const fields={
 room:{view:['วิวหน้าต่าง',views],floor:['พื้น',floors],decor:['ของตกแต่ง',decorNames]},
 person:{
 hair:['ทรงผม',['ผมสั้น','มวยสูง','บ๊อบ','ผมหยิก','แกละคู่','หางม้า']],
 tint:['สีผม',['ดำ','น้ำตาล','เกาลัด','ทอง','เงิน','ชมพู','น้ำเงิน']],
 skin:['สีผิว',['งาช้าง','พีช','น้ำผึ้ง','อำพัน','น้ำตาล','น้ำตาลเข้ม']],
 accessory:['เครื่องประดับ',['ไม่ใส่','แว่นกลม','หมวกแก๊ป','ดอกไม้','หูฟัง','หูแมว','เบเรต์']],
 outfit:['ชุด',['เสื้อยืด','เอี๊ยม','ฮู้ด','กะลาสี','คาร์ดิแกน']]
 }
};
const kind=()=>page===0?'room':'person';
const recipe=()=>page===0?room:costume;
function cancelSuggestion(){
 serial++;$('designStatus').textContent='';$('imagine').disabled=false
}
function refreshStyle(){
 const values=recipe();
 for(const key in fields[kind()])$('part-'+key).selectedIndex=values[key];
 if(page===0){
  [...$('themes').children].forEach((b,i)=>b.setAttribute('aria-pressed',String(i===room.theme)));
  previewRoom(room);formTitle()
 }else{
  look=costume.look;
  const match=presets.findIndex((_,i)=>Object.entries(outfit(i,look)).every(([k,v])=>values[k]===v));
  $('faceName').textContent=match<0?'แบบของฉัน':presets[match][0];
  if(match>=0)avatar=match;
  const today=styledToday();
  [...$('swatches').children].forEach((b,i)=>b.setAttribute('aria-pressed',String(i===today.look)));
  for(const k of ['accessory','outfit'])$('part-'+k).selectedIndex=today[k];
  $('dailyNote').hidden=$('dressMode').value==='manual';
  previewPerson(avatar,today.look,today)
 }
}
function styledToday(){
 const actor=edit?state.people.find(p=>p.id===personId):null;
 return dress($('dressMode').value,actor?.id??((state.people.at(-1)?.id||0)+1),actor?.skill||$('newSkill').value,costume)
}
$('dressMode').onchange=()=>{cancelSuggestion();refreshStyle()};
$('newSkill').oninput=()=>{if($('dressMode').value==='auto')refreshStyle()};
$('workshopOpen').onclick=()=>{
 cancelSuggestion();browse(page===0,page===0?room:styledToday(),send,change)
};
function change(parts){
 if(page===1&&['look','accessory','outfit'].some(k=>k in parts)){
  costume={...styledToday()};$('dressMode').value='manual'
 }
 cancelSuggestion();Object.assign(recipe(),parts);refreshStyle()
}
for(const [section,defs] of Object.entries(fields))for(const [key,[label,options]] of Object.entries(defs)){
 const node=document.createElement('label'),select=document.createElement('select');
 node.textContent=label;select.id='part-'+key;
 options.forEach((name,i)=>select.add(new Option(name,String(i))));
 select.onchange=()=>change({[key]:select.selectedIndex});
 node.append(select);$(section+'Parts').append(node)
}
themes.forEach(([label],i)=>{
 const b=document.createElement('button'),scene=document.createElement('canvas');
 b.type='button';scene.width=192;scene.height=80;
 const c=scene.getContext('2d');c.scale(.3,.25);scenery(c,i);
 b.append(scene,label);b.onclick=()=>change(roomPreset(i));$('themes').append(b)
});
colors.forEach((color,i)=>{
 const b=document.createElement('button');b.type='button';b.title=colorNames[i];b.setAttribute('aria-label','เสื้อสี'+colorNames[i]);
 b.style.setProperty('--color','#'+color);b.onclick=()=>change({look:i});$('swatches').append(b)
});
function cycle(step){
 avatar=(avatar+step+presets.length)%presets.length;change(outfit(avatar,look))
}
$('prevFace').onclick=()=>cycle(-1);
$('nextFace').onclick=()=>cycle(1);
const rand=n=>Math.floor(Math.random()*n);
$('shuffleRoom').onclick=()=>{
 const t=(room.theme+1+rand(5))%6;
 change({theme:t,view:Math.random()<.5?t:rand(6),floor:rand(3),decor:rand(4)})
};
$('shufflePerson').onclick=()=>change({hair:rand(6),tint:rand(7),accessory:rand(7),outfit:rand(5),look:rand(8)});
$('mixPerson').onclick=()=>{
 const box=$('personParts');box.hidden=!box.hidden;
 $('mixPerson').textContent=box.hidden?'แต่งทีละส่วน ＋':'เก็บรายละเอียด −';
 $('mixPerson').setAttribute('aria-expanded',String(!box.hidden))
};
$('undoStyle').onclick=()=>{if(page===1)avatar=original.avatar;change(page===0?original.room:original.costume);if(page===1){$('dressMode').value=original.mode;refreshStyle()}};
$('imagine').onclick=()=>{
 const brief=$('brief').value.trim();
 if(!brief){$('brief').focus();return}
 $('imagine').disabled=true;$('designStatus').textContent='กำลังลองจับคู่สไตล์…';
 send('inspire',{kind:kind(),token:++serial,recipe:recipe(),brief})
};
$('brief').oninput=cancelSuggestion;
$('brief').onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();$('imagine').click()}};
export function suggestion(msg){
 if(!dialog.open||msg.token!==serial||page>1)return;
 $('imagine').disabled=false;
 if(msg.recipe)change(msg.recipe);
 $('designStatus').textContent=msg.error||(msg.model?'ลองแบบนี้ดูนะ ปรับต่อได้เลย':'จับคู่คำกับแบบในเครื่องแล้ว')
}
function setupStyle(){
 cancelSuggestion();
 $('studioTools').hidden=page>1;
 if(page>1)return;
 $('brief').value='';$('brief').placeholder=page?'ผมสีชมพู ใส่หูฟัง':'โทนม่วง วิวเมืองกลางคืน';
 $('designLabel').textContent=state.stylist?'ให้ AI ในเครื่องช่วยออกแบบ':'ลองพิมพ์สไตล์ที่ชอบ';
 $('stylist').textContent=state.stylist?'ใช้ '+state.stylist+' ในเครื่อง':'จับคู่คำไทยในรายการได้ทันที เลือกสมองภายหลังเพื่อให้ AI ช่วยออกแบบ';
 $('designAI').open=false;
 refreshStyle()
}
function beginStyle(selected){
 const i=selected?state.people.indexOf(selected):0;
 avatar=selected?Number(selected.avatar===''||selected.avatar==null?i+1:selected.avatar):initial?1:(state.people.length+1)%presets.length;
 look=selected?Number(selected.look):state.people.length%8;
 room={...(state.roomStyle||roomPreset(0))};
 costume={...outfit(avatar,look),...state.wardrobe?.[selected?.id],look};
 $('dressMode').value=state.dressModes?.[selected?.id]||'manual';
 original={avatar,mode:$('dressMode').value,room:{...room},costume:{...costume}};
 dialog.classList.toggle('editing',edit);
 $('mixRoom').open=false;
 if(!$('personParts').hidden)$('mixPerson').click()
}
export function restyle(data,post,id){
 state=data;send=post;edit=true;initial=false;personId=id;
 const selected=data.people.find(p=>p.id===id);
 beginStyle(selected);
 $('newOffice').value=data.prefs.office||'';
 $('prefs').close();document.body.classList.add('creating');dialog.showModal();
 display(selected?1:0);
 $('stageNumber').textContent=selected?selected.name:'ตกแต่งห้อง';
 $('chapter').textContent=selected?'แต่งตัวให้พนักงาน':'เลือกสไตล์ออฟฟิศ';
 $('forward').textContent='บันทึกสไตล์';
 $('previous').hidden=true
}
function error(message){
 $('creationError').textContent=message;$('creationError').hidden=!message;
 $('forward').disabled=pending=false
}
function formTitle(){
 const title=$('newOffice').value.trim();
 $('brandName').textContent=title||'ออฟฟิศใหม่';
 nameOffice(title)
}
$('newOffice').oninput=()=>{formTitle();if(!pending)error('')};
$('newName').oninput=()=>{if(!pending)error('')};
function display(n){
 error('');page=n;
 for(const section of dialog.querySelectorAll('[data-page]'))section.hidden=Number(section.dataset.page)!==n;
 $('stageNumber').textContent=initial?'ขั้นที่ '+(n+1)+' จาก 4':'ขั้นที่ '+n+' จาก 3';
 [...$('steps').children].forEach((step,i)=>{step.hidden=!initial&&i===0;step.className=i===n?'now':i<n?'passed':''});
 $('chapter').textContent=['ตั้งชื่อออฟฟิศ',initial?'สร้างพนักงานคนแรก':'สร้างพนักงาน','เลือกสมอง','เลือกพลังประมวลผล'][n];
 $('forward').textContent=['สร้างพนักงาน  →','เลือกสมอง  →','เลือกแหล่งประมวลผล  →',initial?'เปิดออฟฟิศ':'เข้าร่วมทีม'][n];
 $('previous').hidden=n===(initial?0:1);$('leaveCreator').hidden=initial;
 const name=$('newName').value.trim();
 if(n!==1)previewPerson(null);
 setupStyle();
 if(n===2){
  openPicker('creatorPicker',state.models,model,send,value=>{
   model=value;
   $('forward').textContent=model?'เลือกแหล่งประมวลผล  →':'เลือกสมองภายหลัง  →'
  },seenBrains);
  seenBrains=true
 }
 if(n===3)$('powerCopy').textContent=name+' · '+(model||'ยังไม่ได้ติดตั้งสมอง');
 dialog.scrollTop=0;
 if(edit)$(n?'nextFace':'shuffleRoom').focus();else if(n<=1)$(n?'newName':'newOffice').focus();else $('forward').focus()
}
function finish(){
 cancelSuggestion();dialog.close();previewPerson(null);previewRoom(null);
 if(edit){edit=false;$('prefs').showModal()}
 document.body.classList.remove('creating');
 nameOffice(state.prefs.office||'Zorju');$('brandName').textContent=state.prefs.office||'Zorju'
}
$('leaveCreator').onclick=()=>{if(!pending)finish()};
dialog.oncancel=e=>{e.preventDefault();if(!initial&&!pending&&!downloading())finish()};
$('previous').onclick=()=>{if(!pending)display(page-1)};
$('founding').onsubmit=e=>{
 e.preventDefault();if(pending||downloading())return;
 if(edit){
  pending=$('forward').disabled=true;
  send('styleSave',{mode:$('dressMode').value,kind:kind(),id:personId,recipe:recipe()});return
 }
 const office=$('newOffice').value.trim(),name=$('newName').value.trim();
 if(page===0&&!office)return error('ใส่ชื่อออฟฟิศก่อนเริ่มสร้างทีม');
 if(page===1){
  if(!name||!/[\p{L}\p{N}]/u.test(name)||!/^[\p{L}\p{N}\p{M}_ -]+$/u.test(name))return error('ใส่ชื่อเล่นที่ใช้เรียกพนักงานได้');
  if(state.people.some(p=>p.name.toLowerCase()===name.toLowerCase()))return error('มีพนักงานชื่อนี้แล้ว')
 }
 if(page<3)return display(page+1);
 pending=$('forward').disabled=true;
 send('recruit',{mode:$('dressMode').value,office,name,skill:$('newSkill').value.trim(),initial,avatar:avatar%4,look,model,compute:'local',roomStyle:room,costume})
};
export function creator(event,post,add=false){
 send=post;
 if(event.event==='styled'){finish();return}
 if(event.event==='styleError'){error(event.text);return}
 if(event.event==='recruitError'){display(1);error(event.text);return}
 if(event.event==='recruited'){finish();return}
 const changed=JSON.stringify(state?.models)!==JSON.stringify(event.models);
 state=event;
 if(dialog.open){
  if(!pending){formTitle();if(page===2&&changed)modelEvent(event);else if(page===3&&changed&&!state.models.includes(model))display(2)}
  return
 }
 if(state.people.length&&!add)return;
 seenBrains=false;initial=!state.people.length;edit=false;beginStyle(null);
 model=state.prefs.model||state.models[0]||'';
 $('newName').value='';$('newSkill').value='';$('newOffice').value=state.prefs.office||'';
 document.body.classList.add('creating');dialog.showModal();formTitle();display(initial?0:1)
}
