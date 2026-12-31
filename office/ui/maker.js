import {duration} from './motion.js';
import {showObject} from './solids.js';
import {sampleMotion,sampleDesk} from './room.js';
import {deskStyle} from './wardrobe.js';
import {add} from './layout.js';
const $=id=>document.getElementById(id);
const studio=$('maker');
let play=true;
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
 if(!busy){
  $('trialView').hidden=true;
  $('trialSheet').removeAttribute('src')
 }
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
 $('objectUse').disabled=$('deleteArt').disabled=busy;
 $('motionIdea').disabled=$('artSize').disabled=$('saveArt').disabled=busy;
 $('testMotion').disabled=$('composeMotion').disabled=busy||!state.models.length;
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
 const item=selected()==='draft'?preview:art;
 const active=item?.motion&&(item===preview||item.use==='motion');
 $('customMotion').hidden=$('customMotion').disabled=!art?.motion;
 $('customMotion').textContent='✦ '+(art?.motion?.action||'ท่าที่ AI ออกแบบ');
 if(art)$('objectUse').value=art.use||'admire';
 $('motionPanel').hidden=desk||!item;
 $('motionIdea').hidden=$('composeMotion').hidden=!art;
 if($('motionIdea').dataset.item!==selected()){
  $('motionIdea').value='';$('motionIdea').dataset.item=selected()
 }
 $('playMotion').hidden=desk||!active;
 $('playMotion').textContent=play?'ดูเฉพาะชิ้นงาน':'▶ ดูท่าทาง';
 const clip=item?.motion;
 $('motionInfo').textContent=clip?
  clip.action+' · '+clip.frames.length+' จังหวะ · '+(clip.tracks?.length??1)+' ชิ้นส่วน · '+duration(clip).toFixed(1)+' วินาที — '+clip.description:
  item===preview?'เก็บเข้าคลังก่อนให้ AI ลองคิดท่าใหม่':'ให้สมองในเครื่องออกแบบท่าทางเฉพาะชิ้นนี้';
 if(clip?.review){
  const r=clip.review,report=document.createElement('div');
  report.className='rehearsed';
  report.textContent=(r.size!==(item.size||$('artSize').value)?'จะลองขนาดใหม่เมื่อเก็บเข้าคลัง':
    '✓ ซ้อมผ่าน · '+(r.redesigns?'ออกแบบใหม่ '+r.redesigns+' ครั้ง · ':'')+r.attempts+' รอบ · '+(r.reshaped?.length?'ปรับรูปทรง '+r.reshaped.length+' ชิ้น · ':'')+
   'ตรวจ '+(r.checked||r.frames)+' เฟรม'+(r.fps?' ที่ '+r.fps+' fps':'')+
   (r.grips?' · สัมผัส '+r.grips+' จุด':'')+' · '+
   (r.subframes?'เช็กเพิ่มระหว่างเฟรม '+r.subframes+' ครั้ง · ':'')+(r.meshes?'ผิวจริง '+r.meshes+' ส่วน · ':'')+(r.vision?'AI ดูภาพ 2 มุมและตรวจระยะ':'ตรวจระยะ 3D เท่านั้น'));
  $('motionInfo').append(report)
 }
 $('testMotion').hidden=!art?.motion;
 $('composeMotion').textContent=clip?'✦ คิดท่าใหม่':'✦ ให้ AI คิดท่า';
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
  $('objectTag').textContent=item?(item.name||'แบบใหม่')+' · '+item.parts.length+' ชิ้นส่วน':'';
  if(active&&play){
   const who=state.people.find(p=>p.name===item.designer||p.id===Number($('artisan').value))||state.people[0];
   showObject(null,sampleMotion({...item,size:item.size||$('artSize').value,use:'motion'},who))
  }else showObject(item?.parts,null,art)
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
 send('makeObject',{actor:id,model:$('artModel').value,brief,size:$('artSize').value,free:$('artMethod').value==='free',kinetic:$('artMethod').value==='kinetic'})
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
$('playMotion').onclick=()=>{play=!play;render()};
$('artSize').onchange=render;
$('testMotion').onclick=()=>{
 if(busy||!state.objects?.[selected()]?.motion)return;
 busy=true;play=true;refresh();send('animateObject',{id:selected(),model:$('artModel').value,retest:true})
};
$('composeMotion').onclick=()=>{
 if(busy||!state.objects?.[selected()])return;
 busy=true;play=true;refresh();send('animateObject',{id:selected(),model:$('artModel').value,direction:$('motionIdea').value.trim()})
};
$('autoDecor').onchange=()=>send('decorToggle',{enabled:$('autoDecor').checked});
$('objectUse').onchange=()=>send('objectUse',{id:selected(),use:$('objectUse').value});
function decorStatus(s){
 $('autoDecor').checked=s?.enabled!==false;
 $('decorNote').textContent=!$('autoDecor').checked?'ปิดการสร้างของอัตโนมัติ · ของเดิมยังใช้งานได้':
 s?.note||'ใช้สมองในเครื่องเมื่อว่าง · วันละ 1 ชิ้น สูงสุด 4 ชิ้นในห้อง'
}
export function trialView(result){
 if(!busy||!studio.open||desk)return;
 $('trialView').hidden=false;
 $('trialSheet').src='data:image/jpeg;base64,'+result.image;
 $('trialStatus').textContent=result.miss?'จับพลาด '+result.miss+' จาก '+result.grips+' จุด':
  result.peak?'พบส่วนที่ซ้อนกัน':result.jumps?'พบจังหวะมือกระโดด':
  'ตรวจระยะผ่าน '+result.frames+' เฟรม · กำลังประเมินท่าทาง'
}
export function makerEvent(m,post){
 send=post;
 switch(m.event){
 case 'decorStatus':decorStatus(m);return;
 case 'state':{
  const before=state?.objects?.[selected()];
  state=m;decorStatus(m.decor);
  const after=state.objects?.[selected()];
  if(studio.open&&(before?.use!==after?.use||before?.motion?.id!==after?.motion?.id))render();
  return
 }
 case 'motionProgress':busy=true;refresh();notice(m.text);break;
 case 'making':play=true;
  busy=true;preview=null;refresh();notice('กำลังให้ '+m.model+' ออกแบบในเครื่อง');render();break;
 case 'made':
  busy=false;preview=m.error?null:m;
  if(preview){$('artName').value='';if(!studio.open)$('openMaker').textContent='✦ โรงประดิษฐ์ · แบบใหม่พร้อมให้ดูแล้ว'}
  refresh(preview?'draft':undefined);
  notice(m.error||m.warning||'หมุนดูแบบก่อนเก็บเข้าคลัง');render();break;
 case 'makerError':
  if(['makeObject','animateObject','storeObject'].includes(m.op))busy=false;
  refresh();notice(m.text);render();break;
 case 'makerSaved':
  if(m.op==='animateObject'){busy=false;refresh(m.id);render();notice('บันทึกท่าใหม่แล้ว ลองดูในฉากได้เลย');break}
  if(m.op==='storeObject'){preview=null;$('openMaker').textContent='✦ โรงประดิษฐ์ · สร้างของด้วย AI และจัดโต๊ะ'}
  refresh(m.op==='storeObject'?m.id:undefined);render();
  notice(m.op==='setDesk'?'จัดโต๊ะเรียบร้อยแล้ว':m.op==='dropObject'?'ลบผลงานแล้ว':'เก็บแล้ว เลือกวางในห้องหรือตั้งบนโต๊ะได้เลย');break
 }
}
