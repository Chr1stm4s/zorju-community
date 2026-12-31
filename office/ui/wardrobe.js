// Local calendar day, employee and personality determine a repeatable, coordinated outfit.
export function dayNumber(date=new Date()){
 return Math.floor(Date.UTC(date.getFullYear(),date.getMonth(),date.getDate())/86400000)
}
const ranges={
 creative:[[3,7,2,4],[1,3,4],[6,3,4]],
 quiet:[[0,6,1,3],[4,0,1],[1,0,3]],
 active:[[2,1,4,0],[2,0,2],[2,4,0]],
 polished:[[1,5,0,6],[4,3,0],[1,6,0]]
};
export function personality(skill){
 return /วาด|ศิลป|ออกแบบ|กราฟิก|สร้างสรรค์|design|art/i.test(skill)?'creative':
  /ขาย|กีฬา|เดินทาง|ตลาด|video|sport/i.test(skill)?'active':/บัญชี|บริหาร|วางแผน|การเงิน|finance/i.test(skill)?'polished':'quiet'
}
export function deskStyle(person,mode){
 const follows=person.desk==='auto'||!person.desk;
 const vibe=follows?(ranges[mode]?mode:personality(person.skill)):person.desk;
 const day=dayNumber()+person.id;
 const color=ranges[vibe]?.[0][day%4]??Number(person.look);
 return {vibe,color,side:ranges[vibe]&&day%2?-1:1}
}
export function dress(mode,id,skill,base,day=dayNumber()){
 if(!mode||mode==='manual')return base;
 if(mode==='auto')mode=personality(skill);
 const [colors,clothes,hats]=ranges[mode];
 const offset=day+Number(id)*17;
 return {...base,look:colors[offset%colors.length],outfit:clothes[offset%clothes.length],accessory:hats[Math.floor(offset/2)%hats.length]}
}
