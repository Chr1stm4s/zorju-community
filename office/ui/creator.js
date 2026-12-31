import {nameOffice,previewPerson} from './room.js';
const $=id=>document.getElementById(id);
const looks=['แว่นกลม','ผมมวย','หมวกแก๊ป','กิ๊บดอกไม้'];
const colors=['398576','325597','d9612d','9666b0','e9a531','b83e45','4989a8','e98a89'];
const colorNames=['เขียว','น้ำเงิน','ส้ม','ม่วง','เหลือง','แดง','ฟ้า','ชมพู'];
const dialog=$('welcome');
let page,initial,avatar,look,model,send,state,pending=false;
function error(message){
 $('creationError').textContent=message;$('creationError').hidden=!message;
 $('forward').disabled=pending=false
}
function formTitle(){
 const title=$('newOffice').value.trim();
 $('brandName').textContent=title||'ออฟฟิศใหม่';
 nameOffice(title)
}
function showPerson(){
 $('faceName').textContent=looks[avatar];
 [...$('swatches').children].forEach((node,i)=>node.setAttribute('aria-pressed',String(i===look)));
 previewPerson(avatar,look)
}
colors.forEach((color,i)=>{
 const b=document.createElement('button');b.type='button';b.title=colorNames[i];b.setAttribute('aria-label','เสื้อสี'+colorNames[i]);
 b.style.setProperty('--color','#'+color);b.onclick=()=>{look=i;showPerson()};$('swatches').append(b)
});
$('prevFace').onclick=()=>{avatar=(avatar+3)%4;showPerson()};
$('nextFace').onclick=()=>{avatar=(avatar+1)%4;showPerson()};
$('newOffice').oninput=formTitle;
function options(){
 const list=$('brains');list.replaceChildren();
 const models=state.models;
 if(!models.includes(model))model=models[0]||'';
 for(const m of models.length?models:['']){
  const btn=document.createElement('button');btn.type='button';btn.className='choice';
  const title=document.createElement('strong'),tag=document.createElement('em'),desc=document.createElement('span');
  title.textContent=m||'เลือกภายหลัง';
  const size=Number(m.match(/(\d+(?:\.\d+)?)b\b/i)?.[1]);
  desc.textContent=!m?'ยังไม่พบโมเดลในเครื่อง เปิด Ollama แล้วเพิ่มโมเดลก่อนเริ่มใช้ AI หรือเข้าห้องไปตั้งค่าภายหลัง':
   size<=3?'รุ่นเล็ก เหมาะกับการคุยและงานสั้น ๆ':size>=7?'เหมาะกับงานหลายขั้นตอน ใช้หน่วยความจำมากขึ้น':'โมเดลที่พบในเครื่องนี้';
  tag.textContent=m===model?'✓ เลือกแล้ว':'';
  btn.setAttribute('aria-pressed',String(m===model));
  btn.append(title,tag,desc);list.append(btn);
  btn.onclick=()=>{model=m;for(const b of list.children){b.setAttribute('aria-pressed',String(b===btn));b.querySelector('em').textContent=b===btn?'✓ เลือกแล้ว':''}}
 }
 $('scanModels').disabled=false;$('scanModels').textContent='ค้นหาโมเดลอีกครั้ง'
}
$('scanModels').onclick=()=>{$('scanModels').disabled=true;$('scanModels').textContent='กำลังค้นหา…';send('refresh')};
function display(n){
 error('');page=n;
 for(const section of dialog.querySelectorAll('[data-page]'))section.hidden=Number(section.dataset.page)!==n;
 $('stageNumber').textContent=initial?'ขั้นที่ '+(n+1)+' จาก 4':'ขั้นที่ '+n+' จาก 3';
 [...$('steps').children].forEach((step,i)=>{step.hidden=!initial&&i===0;step.className=i===n?'now':i<n?'passed':''});
 $('chapter').textContent=['ตั้งชื่อออฟฟิศ',initial?'สร้างพนักงานคนแรก':'สร้างพนักงาน','เลือกสมอง','เลือกพลังประมวลผล'][n];
 $('forward').textContent=['สร้างพนักงาน  →','เลือกสมอง  →','เลือกแหล่งประมวลผล  →',initial?'เปิดออฟฟิศ':'เข้าร่วมทีม'][n];
 $('previous').hidden=n===(initial?0:1);$('leaveCreator').hidden=initial;
 const name=$('newName').value.trim();
 if(n===1)showPerson();else previewPerson(null);
 if(n===2){$('brainCopy').textContent='เลือกโมเดลให้ '+name+' พนักงานแต่ละคนใช้สมองต่างกันได้';options()}
 if(n===3)$('powerCopy').textContent=name+' · '+(model||'ยังไม่ได้ติดตั้งสมอง');
 dialog.scrollTop=0;
 if(n<=1)$(n?'newName':'newOffice').focus();else $('forward').focus()
}
function finish(){
 dialog.close();previewPerson(null);document.body.classList.remove('creating');
 nameOffice(state.prefs.office||'Zorju');$('brandName').textContent=state.prefs.office||'Zorju'
}
$('leaveCreator').onclick=finish;
dialog.oncancel=e=>{e.preventDefault();if(!initial&&!pending)finish()};
$('previous').onclick=()=>{if(!pending)display(page-1)};
$('founding').onsubmit=e=>{
 e.preventDefault();if(pending)return;
 const office=$('newOffice').value.trim(),name=$('newName').value.trim();
 if(page===0&&!office)return error('ใส่ชื่อออฟฟิศก่อนเริ่มสร้างทีม');
 if(page===1){
  if(!name||!/[\p{L}\p{N}]/u.test(name)||!/^[\p{L}\p{N}\p{M}_ -]+$/u.test(name))return error('ใส่ชื่อเล่นที่ใช้เรียกพนักงานได้');
  if(state.people.some(p=>p.name.toLowerCase()===name.toLowerCase()))return error('มีพนักงานชื่อนี้แล้ว')
 }
 if(page<3)return display(page+1);
 pending=$('forward').disabled=true;
 send('recruit',{office,name,skill:$('newSkill').value.trim(),initial,avatar,look,model,compute:'local'})
};
export function creator(event,post,add=false){
 send=post;
 if(event.event==='recruitError'){display(1);error(event.text);return}
 if(event.event==='recruited'){finish();return}
 const changed=JSON.stringify(state?.models)!==JSON.stringify(event.models);
 state=event;
 if(dialog.open){
  if(!pending){formTitle();if(changed&&page>=2)display(2);else if(page===2&&$('scanModels').disabled)options()}
  return
 }
 if(state.people.length&&!add)return;
 initial=!state.people.length;avatar=initial?1:(state.people.length+1)%4;look=state.people.length%8;
 model=state.prefs.model||state.models[0]||'';
 $('newName').value='';$('newSkill').value='';$('newOffice').value=state.prefs.office||'';
 document.body.classList.add('creating');dialog.showModal();formTitle();display(initial?0:1)
}
