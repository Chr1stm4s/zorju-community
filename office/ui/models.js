const $=id=>document.getElementById(id);
let send,choose,selected,catalog,local=[],busy=false,manual=false;
const library=$('library');
function lock(value){
 busy=value;
 for(const id of ['forward','previous','leaveCreator','exitLibrary','acceptBrain','scanModels'])$(id).disabled=value;
 $('transfer').hidden=!value;$('cancelPull').disabled=false;
 $('progress').firstChild.style.width='0%';
}
export function downloading(){return busy}
function pick(name){
 selected=name;manual=true;choose(name);
 for(const b of $('brains').children)if(b.dataset.name!==undefined){
  const active=b.dataset.name===name;
  b.setAttribute('aria-pressed',String(active));
  b.querySelector('em').textContent=active?'✓ เลือกแล้ว':'ใช้รุ่นนี้'
 }
 $('acceptBrain').disabled=!name||busy
}
function render(){
 const list=$('brains');list.replaceChildren();
 const m=catalog?.machine,best=catalog?.recommended;
 $('spec').textContent=m?('RAM '+(m.ram||'?')+' GB · ว่าง '+m.free+' GB\n'+(m.gpu?m.gpu+' · '+m.vram+' GB':'CPU · '+m.threads+' เธรด')):'กำลังตรวจสเปกเครื่อง…';
 const rows=catalog?.options||[];
 const names=[...new Set([best,...local,...rows.map(r=>r.name)].filter(Boolean))];
 $('welcome').classList.toggle('noModel',!local.length);
 if(!names.length&&!catalog){$('acceptBrain').disabled=true;return}
 for(const name of names){
  const info=rows.find(r=>r.name===name),installed=local.includes(name),available=installed||!name;
  const b=document.createElement('button');b.type='button';b.className='choice';b.disabled=busy;
  const title=document.createElement('strong'),tag=document.createElement('em'),desc=document.createElement('span');
  title.textContent=name.replace(/^qwen3.5:(.+)b$/,'Qwen 3.5 · $1B')||'เลือกภายหลัง';
  if(name&&name===best){
   b.classList.add('recommended');
   const badge=document.createElement('b');badge.textContent='แนะนำ';title.prepend(badge)
  }
  if(available){
   b.dataset.name=name;
   b.setAttribute('aria-pressed',String(name===selected));
   tag.textContent=name===selected?'✓ เลือกแล้ว':'ใช้รุ่นนี้';
   desc.textContent=name?'มีในเครื่องแล้ว':'เข้าออฟฟิศก่อน แล้วติดตั้งสมองในหน้าตั้งค่า';
   b.onclick=()=>pick(name)
  }else{
   b.disabled=busy||!info?.space;
   tag.textContent=info?.space?'↓ ≈ '+info.gb+' GB':'พื้นที่ไม่พอ';
   desc.textContent=catalog.needsRuntime?'ติดตั้ง Ollama (+2.1 GB) และดาวน์โหลด':'ดาวน์โหลดและเลือกใช้';
   if(!info?.space)desc.textContent='เพิ่มพื้นที่ว่าง แล้วกดค้นหาอีกครั้ง';
   else if(!info.suitable)desc.textContent+=' · อาจช้าเกินไป';
   b.onclick=()=>{
    if(busy)return;
    lock(true);render();$('notice').textContent='กำลังเตรียมดาวน์โหลด…';
    send('download',{name,approved:catalog.needsRuntime})
   }
  }
  if(name&&name===best){
   const why=info.gb<=1.3?'ใช้หน่วยความจำน้อย':info.gb<=3.1?'เหมาะกับงานสั้น ๆ':info.gb<=4?'สมดุลความเร็วและคุณภาพ':'เหมาะกับงานหลายขั้นตอน';
   desc.textContent=installed?'มีในเครื่องแล้ว · '+why:why+'\n'+desc.textContent+'  →'
  }
  b.append(title,tag,desc);list.append(b)
 }
 $('scanModels').hidden=busy;
 $('acceptBrain').disabled=!selected||busy
}
export function openPicker(target,models,current,post,onChoose,keep=false){
 send=post;choose=onChoose;local=models;selected=current;catalog=null;manual=keep;
 if(!local.includes(selected))selected=local[0]||'';
 choose(selected);
 $(target).insertBefore($('picker'),target==='library'?$('acceptBrain'):null);
 if(target==='library')library.showModal();
 $('notice').textContent='';render();send('catalog')
}
export function modelEvent(e){
 if(!$('picker').closest('dialog[open]'))return;
 if(e.event==='catalog'){
  catalog=e;
  if(!manual&&!busy&&local.includes(e.recommended)&&!library.open){selected=e.recommended;choose(selected)}
  if(!busy)$('notice').textContent=!e.recommended?'ยังไม่มีรุ่นที่ตรงกับหน่วยความจำและพื้นที่ว่างของเครื่องนี้':'';
  render();
 }else if(e.event==='state'){
  local=e.models;
  if(!busy&&!local.includes(selected)){selected=local[0]||'';choose(selected)}
  render()
 }else if(e.event==='download'){
  if(e.done||e.error){
   lock(false);render();
   $('notice').textContent=e.error||'ติดตั้งและเลือก '+e.name+' แล้ว';
   if(e.done){pick(e.name);$('brains').scrollTop=0}
  }else{
   $('notice').textContent=e.label+(e.percent==null?'':' · '+e.percent+'%');
   $('progress').firstChild.style.width=(e.percent||0)+'%'
  }
 }
}
$('cancelPull').onclick=()=>{send('cancelDownload');$('cancelPull').disabled=true;$('notice').textContent='กำลังหยุด…'};
$('scanModels').onclick=()=>{send('refresh');send('catalog')};
library.oncancel=e=>{if(busy)e.preventDefault()};
$('exitLibrary').onclick=()=>library.close();
$('acceptBrain').onclick=()=>{if(selected&&!busy){$('model').value=selected;library.close()}};
