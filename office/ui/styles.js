// Only the renderer creates shapes. A recipe selects from these small, interchangeable parts.
export const themes=[
 // name, view, floor, trim, desk, plaster, boards, sofa, cushions, backdrop, sunlight
 ['บ้านไม้',0,0,0xb86434,0xe89b53,0xe5b991,'#c58458',0x87973f,0xabaf55,'#3e6360','#102b30',0xffe2b5],
 ['ซากุระ',1,1,0xab5269,0xf4ac9f,0xffe0de,'#edb5af',0xc86f92,0xf6a4b7,'#855972','#361f40',0xffe5ed],
 ['ริมทะเล',2,0,0x21617c,0x95cdd0,0xd9f4ee,'#dfcba6',0x347d9e,0x75c4c5,'#408a9d','#102e49',0xfff7e4],
 ['บ้านในป่า',3,2,0x4a4636,0x98723e,0x94ac8d,'#966846',0x386654,0x76a363,'#496b4c','#102d2a',0xffedc2],
 ['เมืองยามค่ำ',4,1,0x243452,0x596499,0x4e5188,'#485177',0x603e91,0x8a6ecc,'#3e4678','#111630',0x9fcaff],
 ['ดวงดาว',5,2,0x665b94,0xb398d5,0xd4c6ed,'#a8a0c8',0x7759a7,0xb69cdf,'#726097','#261e47',0xeee0ff]
];
export const decorNames=['เถาไม้','โคมกระดาษ','ธงผ้า','สายไฟดาว'];
export const floors=['ไม้กระดาน','กระเบื้อง','ไม้สลับลาย'];
export const views=['สวนแดดอุ่น','ซากุระ','ทะเล','ภูเขา','เมืองกลางคืน','ทางช้างเผือก'];
export const roomPreset=i=>({theme:i,view:i,floor:themes[i][2],decor:[0,1,2,0,3,3][i]});
export const presets=[
 ['แว่นกลม',0,0,1,1,0],['ผมมวย',1,1,2,0,1],['หมวกแก๊ป',0,0,1,2,2],['กิ๊บดอกไม้',2,2,3,3,3],
 ['ดีเจ',3,6,4,4,2],['หูแมว',4,5,0,5,4],['จิตรกร',2,3,5,6,1],['นักอ่าน',5,4,2,1,4],
 ['นักวิ่ง',5,2,4,0,2],['แกละคู่',4,1,3,3,3],['แฟชั่น',3,3,5,1,3],['นักดนตรี',0,4,1,4,4]
];
export function outfit(i,look){
 const [,hair,tint,skin,accessory,outfit]=presets[i%presets.length];
 return {hair,tint,skin,accessory,outfit,look:Number(look)}
}
export const shirts=['398576','325597','d9612d','9666b0','e9a531','b83e45','4989a8','e98a89'];
export const skinTones=[0xffd4b3,0xffb57b,0xe99b65,0xc87540,0x985537,0x64392c];
export const hairColors=[0x211b25,0x48261e,0x903f29,0xe9a656,0xdbd8de,0xee89ac,0x445295];

export function scenery(c,view){
 const gradient=c.createLinearGradient(0,0,0,320);
 const [top,low]=[['#fff6bc','#ffc562'],['#ffc6df','#fff4dd'],['#73cef4','#fff6cf'],['#7dbdbf','#fffac9'],['#161541','#c6619a'],['#271953','#b886f8']][view];
 gradient.addColorStop(0,top);gradient.addColorStop(1,low);
 c.fillStyle=gradient;c.fillRect(0,0,640,320);
 function circle(x,y,r,color){c.fillStyle=color;c.beginPath();c.arc(x,y,r,0,Math.PI*2);c.fill()}
 if(view>=4){
  for(let i=0;i<165;i++)circle((i*137)%640,145+141*Math.sin(i*i),i%6===0?2.8:1.2,'#fffbee');
  circle(430,75,41,'#fffcc8');circle(447,61,36,view===4?'#402862':'#51308f')
 }else circle(431,84,45,'#fffadc');
 if(view<2){
  for(let i=0;i<350;i++){
   const colors=view?['#ffb0bf','#f484a5','#ffdfed','#fff9ee']:['#e0b83c','#a9c443','#659044','#ffffd5'];
   const x=320+315*Math.sin(17*i),y=156+181*Math.cos(i*7.3);
   if(view&&y<215&&x>288&&x<548)continue;
   circle(x,y,6+16*(i%6)/5,colors[i%4]+'99')
  }
 }else if(view===2){
  c.fillStyle='#239dba';c.fillRect(0,145,640,180);
  for(let i=0;i<80;i++){c.fillStyle=i%3?'#b4ffff88':'#1b6998';c.fillRect(i*57%640,150+(i*47)%170,42,3)}
  c.fillStyle='#fffae5';c.beginPath();c.moveTo(240,174);c.lineTo(240,75);c.lineTo(180,174);c.fill();
  c.fillStyle='#a5452a';c.fillRect(175,182,100,10)
 }else if(view===4){
  for(let i=0;i<16;i++){
   const x=i*41,h=120+85*Math.sin(i*1.6);
   c.fillStyle=i%2?'#1e2d56':'#342858';c.fillRect(x,320-h,41,h);
   for(let j=0;j<h-19;j+=23)for(let k=0;k<2;k++){
    c.fillStyle=(i+j+k)%3?'#ffd687':'#6deafa';c.fillRect(x+9+k*15,331-h+j,7,12)
   }
  }
 }else{
  for(let j=0;j<3;j++){
   c.fillStyle=(view===3?['#78a490','#438675','#195b54']:['#8766cb','#5a4fa8','#383668'])[j];
   c.beginPath();c.moveTo(0,320);
   for(let x=0;x<721;x+=34)c.lineTo(x,163+52*j+57*Math.sin(x/62+j)+11*Math.cos(x/33));
   c.lineTo(720,320);c.fill()
  }
 }
}
