// Nearby employees exchange a short route forecast. A bilateral agreement
// stays in effect until the crossing clears, so neither keeps changing sides.
const distance=(a,b)=>Math.hypot(a.x-b.x,a.z-b.z);
function intent(a){
 if(!a.node.visible||!a.goal||!a.path?.length||a.path[0].lower||a.path[0].rise||a.pose>.1)return;
 const p=a.node.position;
 let end=p;
 for(const point of a.path){
  if(point.lower||point.rise)break;
  end=point;
  if(distance(p,end)>1.25)break
 }
 const length=distance(p,end);
 if(length<.46)return;
 return {a,x:p.x,z:p.z,dx:(end.x-p.x)/length,dz:(end.z-p.z)/length}
}
function meeting(p,q){
 const x=q.x-p.x,z=q.z-p.z,u=p.dx-q.dx,v=p.dz-q.dz;
 if(x*x+z*z>11.56||u*u+v*v<.9)return;
 const t=(x*u+z*v)/(u*u+v*v);
 if(t<.08||t>2.6||Math.hypot(x-t*u,z-t*v)>1.28)return;
 return {x:p.x+p.dx*t,z:p.z+p.dz*t,t}
}
// The responder checks space on both sides and behind them before offering
// to step aside. If only one employee has room, that decides the order.
function offer(p,q,lane,people){
 let best;
 for(const back of [0,.6,1.2,1.8])for(const side of [1,-1]){
  for(const width of [1.35,.95,.6]){
   const x=p.x+side*width*p.dz-back*p.dx,z=p.z-side*width*p.dx-back*p.dz;
   const gap=Math.abs((x-q.x)*q.dz-(z-q.z)*q.dx);
   if(gap<1.24||people.some(b=>b!==p.a&&b.node.visible&&distance(b.node.position,{x,z})<1.32))continue;
   if(![.25,.5,.75,1].every(k=>lane(p.x+(x-p.x)*k,p.z+(z-p.z)*k)))continue;
   const cost=Math.hypot(width,back)+back*.5+(side===1?0:.12);
   if(!best||cost<best.cost)best={x,z,cost}
  }
 }
 return best
}
export class Passage{
 constructor(){this.reset()}
 reset(){
  this.pacts=new Set();this.roles=new Map();this.credit=new WeakMap();this.cool=new WeakMap();
  this.dialog=null;this.exchanges=0
 }
 update(people,lane,t){
  this.roles.clear();
  for(const pact of this.pacts){
   const {lead,other,slot,when,at,heading}=pact;
   const p=lead.node.position,q=other.node.position;
   const passed=(p.x-at.x)*heading.dx+(p.z-at.z)*heading.dz;
   if(!people.includes(lead)||!people.includes(other)||!intent(lead)||!intent(other)||
      t-when>3.3||passed>.65||t-when>.45&&distance(p,q)>3.45){
    this.pacts.delete(pact);
    if(slot&&!other.path?.[0]?.lower&&!other.path?.[0]?.rise)other.goal=null;
    this.cool.set(other,t+.6);this.cool.set(lead,t+.6);
    continue
   }
   this.roles.set(lead,{lead:true,pact});this.roles.set(other,{slot,pact})
  }
  const ready=people.filter(a=>!this.roles.has(a)&&!(this.cool.get(a)>t)).map(intent).filter(Boolean);
  const pairs=[];
  for(let i=0;i<ready.length;i++)for(let j=0;j<i;j++){
   const p=ready[j],q=ready[i],at=meeting(p,q);
   if(at)pairs.push({p,q,at})
  }
  for(const {p,q,at} of pairs.sort((a,b)=>a.at.t-b.at.t)){
   if(this.roles.has(p.a)||this.roles.has(q.a))continue;
   const a=offer(p,q,lane,people),b=offer(q,p,lane,people);
   const priority=r=>(this.credit.get(r.a)||0)+(r.a.work?1:0)-distance(r,at)*.5;
   const first=a&&!b?false:b&&!a?true:priority(p)+(a?.cost||0)>=priority(q)+(b?.cost||0);
   const [lead,other,slot,heading]=first?[p.a,q.a,b,p]:[q.a,p.a,a,q];
   const pact={lead,other,slot,when:t,at,heading};
   this.credit.set(lead,0);this.credit.set(other,(this.credit.get(other)||0)+2);
   this.pacts.add(pact);this.exchanges++;
   this.roles.set(lead,{lead:true,pact});this.roles.set(other,{slot,pact});
   if(!this.dialog||t-this.dialog.when>4)this.dialog=pact
  }
 }
 guide(a){
  const role=this.roles.get(a);
  if(!role)return null;
  const {lead,other,slot}=role.pact;
  if(role.lead){
   const open=!slot||distance(other.node.position,slot)<.6;
   return {speed:open?1:.66,ignore:open?other:null}
  }
  if(!slot)return {speed:.55};
  return {point:slot,speed:Math.min(1,distance(a.node.position,slot)*2.8),ignore:lead}
 }
 words(a,t){
  const d=this.dialog;
  if(!d)return '';
  const elapsed=t-d.when;
  if(a===d.lead&&elapsed>=0&&elapsed<1.24)return d.other.name+' ขอผ่านก่อนนะ';
  if(a===d.other&&elapsed>=1.24&&elapsed<2.85)return d.slot?'ได้เลย เดี๋ยวขยับให้':'ได้เลย เดี๋ยวชะลอให้';
  return ''
 }
}
