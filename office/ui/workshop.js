import {scenery,shirts} from './styles.js';
const $=id=>document.getElementById(id);
const schema={
 R:{theme:6,view:6,floor:3,decor:4},
 P:{hair:6,tint:7,skin:6,accessory:7,outfit:5,look:8},
 C:{accessory:7,outfit:5,look:8}
};
const examples=[
 ['กระท่อมชมดาว','ZJ1-R-0523'],['สวนริมทะเล','ZJ1-R-2200'],['โคมไฟกลางเมือง','ZJ1-R-4411'],
 ['นักวาดสีน้ำ','ZJ1-P-232616'],['ดีเจยามค่ำ','ZJ1-P-363423'],['ชุดนักเดินทาง','ZJ1-C-220'],['เอี๊ยมวันหยุด','ZJ1-C-314']
].map(([title,code])=>({title,code,author:'Zorju'}));
export function decode(code){
 if(!/^ZJ1-[RPC]-[0-9]{3,6}$/.test(code))return null;
 const spec=schema[code[4]],keys=Object.keys(spec);
 if(code.length!==6+keys.length)return null;
 const result={};
 for(const [i,key] of keys.entries()){
  const n=Number(code[i+6]);if(n>=spec[key])return null;
  result[key]=n
 }
 return result
}
export function encode(tag,values){return 'ZJ1-'+tag+'-'+Object.keys(schema[tag]).map(k=>values[k]).join('')}
let room,send,apply,design,community=[];
const dialog=$('workshop');
function compatible(code){return decode(code)&&(code[4]==='R')===room}
function use(code){
 if(!compatible(code)){$('wsStatus').textContent='รหัสไม่ถูกต้องหรือเป็นแบบคนละประเภท';return}
 dialog.close();apply(decode(code))
}
function cards(){
 const el=$('wsCards');el.replaceChildren();
 for(const item of [...community,...examples]){
  if(!compatible(item.code))continue;
  const b=document.createElement('button'),title=document.createElement('b'),note=document.createElement('small');
  b.type='button';title.textContent=item.title;
  note.textContent=(room?'ห้อง':item.code[4]==='C'?'ชุด':'ตัวละคร')+' · '+item.author;
  const canvas=document.createElement('canvas'),c=canvas.getContext('2d'),v=decode(item.code);
  canvas.width=160;canvas.height=96;
  if(room){c.scale(.25,.3);scenery(c,v.view)}
  else{
   c.fillStyle='#eee5cc';c.fillRect(0,0,160,96);
   c.fillStyle='#'+shirts[v.look];c.beginPath();
   for(const [x,y] of [[63,10],[46,15],[27,41],[44,53],[52,43],[52,86],[108,86],[108,43],[116,53],[133,41],[114,15],[97,10],[89,21],[71,21]])c.lineTo(x,y);
   c.fill();c.fillStyle='#fff2cc';c.font='bold 20px Anuphan';c.fillText(['✦','▤','⌁','♥','★'][v.outfit],71,55)
  }
  b.append(canvas,title,note);b.onclick=()=>use(item.code);el.append(b)
 }
}
function updateCode(){
 $('wsCode').value=encode(room?'R':$('onlyClothes').checked?'C':'P',design)
}
export function browse(isRoom,values,post,onUse){
 room=isRoom;send=post;apply=onUse;design={...values};
 $('wsTitle').textContent=room?'Workshop · ห้อง':'Workshop · ตัวละครและชุด';
 $('onlyClothes').parentElement.hidden=room;$('onlyClothes').checked=false;
 $('wsName').value='';$('wsInput').value='';$('wsStatus').textContent='';
 $('wsShare').open=false;updateCode();cards();dialog.showModal()
}
$('wsExit').onclick=()=>dialog.close();
$('onlyClothes').onchange=updateCode;
$('wsImport').onclick=()=>use($('wsInput').value.trim().toUpperCase());
$('wsCode').onclick=()=>{ $('wsCode').select() };
$('wsCopy').onclick=()=>{
 $('wsCode').select();
 $('wsStatus').textContent=document.execCommand('copy')?'คัดลอกรหัสแล้ว':'กด Ctrl+C เพื่อคัดลอกรหัส'
};
$('wsPost').onclick=()=>{
 const title=$('wsName').value.trim();
 if(!/^[\p{L}\p{M}\p{N} ._-]{1,44}$/u.test(title)){
  $('wsStatus').textContent='ตั้งชื่อแบบด้วยตัวอักษรหรือตัวเลขก่อนแชร์';return
 }
 send('shareDesign',{title,code:$('wsCode').value})
};
$('wsFetch').onclick=()=>{$('wsStatus').textContent='กำลังดูผลงานบน GitHub…';send('gallery')};
export function galleryEvent(data){
 if(data.cards){community=data.cards;cards()}
 $('wsStatus').textContent=data.error||'พบแบบที่ใช้ได้จากชุมชน '+community.filter(x=>compatible(x.code)).length+' แบบ'
}
