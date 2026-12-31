import {showObject} from './solids.js';
import {sampleDesk} from './room.js';
import {deskStyle} from './wardrobe.js';
import {add} from './layout.js';
const $=id=>document.getElementById(id);
const studio=$('maker');
let state,send,preview=null,desk=false,busy=false,confirm='';
const notice=text=>$('makeStatus').textContent=text;
const selected=()=>$('artList').value;
const actor=()=>state.people.find(a=>a.id===Number($('deskActor').value));
function options(id,rows,preferred){
 const s=$(id),value=preferred??s.value;
 s.replaceChildren(...rows.map(([name,key])=>new Option(name,key)));
 if(rows.some(r=>String(r[1])===value))s.value=value
}
function refresh(preferred){
 const actors=state.people.map(a=>[a.name,a.id]);
 options('artisan',[['ฉันบอกแบบเอง',''],...actors]);
 options('deskActor',actors);
 options('artModel',state.models.map(m=>[m,m]),$('artModel').value||state.prefs.model);
 const rows=Object.entries(state.objects||{}).map(([id,s])=>[s.name,id]);
 options('artList',[...(preview?[['✦ แบบรอเก็บ','draft']]:[]),...rows],preferred);
 if(!rows.length&&!preview)options('artList',[['ยังไม่มีผลงาน','']]);
 options('deskGift',[['ไม่วางของจากคลัง',''],...rows]);
 $('deskTab').disabled=!actors.length;
 $('invent').disabled=busy||!state.models.length;
 $('artModel').disabled=$('artisan').disabled=$('artMethod').disabled=busy;
 $('cancelMake').hidden=!busy;
 $('invent').textContent=busy?'กำลังสร้างแบบ…':'✦ สร้างตัวอย่าง 3D';
 $('deleteArt').textContent='ลบ';confirm=''
}
function render(){
 if(!studio.open)return;
 const art=state.objects?.[selected()];
 $('makePage').hidden=desk;$('deskPage').hidden=!desk;
 $('makeTab').setAttribute('aria-pressed',String(!desk));$('deskTab').setAttribute('aria-pressed',String(desk));
 $('artActions').hidden=!art;
 $('usePanel').hidden=desk||!art;
 if(art)$('objectUse').value=art.use||'admire';
 $('keepArt').hidden=selected()!=='draft';
 $('placeArt').disabled=!!state.floorPlan?.[selected()];
 $('placeArt').textContent=$('placeArt').disabled?'อยู่ในห้องแล้ว':'วางในห้อง';
 if(desk){
  const a=actor();if(!a)return;
  const draft={...a,desk:$('deskStyle').value};
  const style=deskStyle(draft,state.dressModes?.[a.id]).vibe;
  const why={creative:'สายสร้างสรรค์ · โคมไฟกับกระบอกดินสอสี',quiet:'สายสงบ · หนังสือและมุมต้นไม้',active:'สายลุย · กระติกน้ำกับลูกบอล',polished:'สายเนี้ยบ · แฟ้มและสมุดจัดเป็นแถว'};
  $('deskSummary').textContent=why[style]?why[style]+' เปลี่ยนสีและสลับมุมทุกวัน':'จัดแบบคงที่ · '+style;
  $('objectTag').textContent='โต๊ะของ '+a.name;
  showObject(null,sampleDesk(draft,state.objects?.[$('deskGift').value]||null))
 }else{
  const item=selected()==='draft'?preview:art;
  $('objectTag').textContent=item?(item.name||'แบบใหม่')+' · '+item.parts.length+' ชิ้นส่วน':'';
  showObject(item?.parts,null,art)
 }
}
function chooseDesk(){
 const a=actor();if(!a)return;
 desk=true;$('deskStyle').value=a.desk||'auto';
 $('deskGift').value=state.deskArt?.[a.id]||'';notice('');render()
}
export function openMaker(id=null){
 $('prefs').close();studio.showModal();desk=false;
 refresh(preview?'draft':undefined);
 if(id){$('deskActor').value=id;chooseDesk()}
 else{
  notice(busy?'รอแบบจากสมองในเครื่อง…':state.models.length?'':'ดาวน์โหลดสมองในหน้าตั้งค่าก่อนสร้างของ');
  render()
 }
}
function close(){studio.close();showObject(null);$('prefs').showModal()}
studio.oncancel=e=>{e.preventDefault();close()};
$('exitMaker').onclick=close;
$('openMaker').onclick=()=>openMaker();
$('deskActor').onchange=$('deskTab').onclick=chooseDesk;
$('deskStyle').onchange=$('deskGift').onchange=()=>{notice('');render()};
$('makeTab').onclick=()=>{desk=false;notice('');render()};
$('artList').onchange=()=>{desk=false;notice('');refresh();render()};
$('artisan').onchange=()=>{
 const p=state.people.find(a=>a.id===Number($('artisan').value));
 const model=p?.model||state.prefs.model;
 if(state.models.includes(model))$('artModel').value=model
};
$('invent').onclick=()=>{
 const brief=$('idea').value.trim(),id=Number($('artisan').value);
 if(!brief&&!id){notice('ลองบอกสีและรูปทรง หรือเลือกพนักงานให้ช่วยคิด');return}
 if(busy)return;
 busy=true;preview=null;refresh();render();notice('กำลังเตรียมแบบ…');
 send('makeObject',{actor:id,model:$('artModel').value,brief,free:$('artMethod').value==='free'})
};
$('cancelMake').onclick=()=>send('cancelObject');
$('saveArt').onclick=()=>{
 const name=$('artName').value.trim();
 if(!name){notice('ตั้งชื่อก่อนเก็บเข้าคลัง');return}
 send('storeObject',{name,id:preview.id,size:$('artSize').value})
};
$('placeArt').onclick=()=>{
 const id=selected();
 if(!state.objects[id]||state.floorPlan?.[id])return;
 studio.close();showObject(null);$('arrange').click();add(id)
};
$('giftArt').onclick=()=>{chooseDesk();$('deskGift').value=selected();render()};
$('saveDesk').onclick=()=>send('setDesk',{actor:actor().id,id:$('deskGift').value,mode:$('deskStyle').value});
$('deleteArt').onclick=()=>{
 if(confirm!==selected()){confirm=selected();$('deleteArt').textContent='ยืนยันลบ';notice('กดอีกครั้งเพื่อลบชิ้นนี้ถาวร');return}
 send('dropObject',{id:selected()})
};
$('autoDecor').onchange=()=>send('decorToggle',{enabled:$('autoDecor').checked});
$('objectUse').onchange=()=>send('objectUse',{id:selected(),use:$('objectUse').value});
function decorStatus(s){
 $('autoDecor').checked=s?.enabled!==false;
 $('decorNote').textContent=!$('autoDecor').checked?'ปิดการสร้างของอัตโนมัติ · ของเดิมยังใช้งานได้':
 s?.note||'ใช้สมองในเครื่องเมื่อว่าง · วันละ 1 ชิ้น สูงสุด 4 ชิ้นในห้อง'
}
export function makerEvent(m,post){
 send=post;
 switch(m.event){
 case 'decorStatus':decorStatus(m);return;
 case 'state':{
  const before=state?.objects?.[selected()]?.use;
  state=m;decorStatus(m.decor);
  if(studio.open&&before!==state.objects?.[selected()]?.use)render();
  return
 }
 case 'making':
  busy=true;preview=null;refresh();notice('กำลังให้ '+m.model+' ออกแบบในเครื่อง');render();break;
 case 'made':
  busy=false;preview=m.error?null:m;
  if(preview){$('artName').value='';if(!studio.open)$('openMaker').textContent='✦ โรงประดิษฐ์ · แบบใหม่พร้อมให้ดูแล้ว'}
  refresh(preview?'draft':undefined);
  notice(m.error||'หมุนดูแบบก่อนเก็บเข้าคลัง');render();break;
 case 'makerError':
  if(m.op==='makeObject')busy=false;
  refresh();notice(m.text);render();break;
 case 'makerSaved':
  if(m.op==='storeObject'){preview=null;$('openMaker').textContent='✦ โรงประดิษฐ์ · สร้างของด้วย AI และจัดโต๊ะ'}
  refresh(m.op==='storeObject'?m.id:undefined);render();
  notice(m.op==='setDesk'?'จัดโต๊ะเรียบร้อยแล้ว':m.op==='dropObject'?'ลบผลงานแล้ว':'เก็บแล้ว เลือกวางในห้องหรือตั้งบนโต๊ะได้เลย');break
 }
}
