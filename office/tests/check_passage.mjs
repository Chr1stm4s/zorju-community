import assert from 'node:assert/strict';
import {Passage} from '../ui/passage.js';

function walker(name,z){
 const goal={x:0,z:-z*3};
 return {name,goal,path:[goal],node:{visible:true,position:{x:0,z}},pose:0}
}
const a=walker('A',-1),b=walker('B',1),c=walker('C',-1.8);
const group=new Passage(),free=()=>true;
group.update([a,b,c],free,0);
assert.equal(group.exchanges,1);
assert.equal(group.roles.size,2);
assert.equal(group.guide(c),null);
assert.equal(group.dialog.lead,a);
assert.ok(group.guide(b).point);
assert.match(group.words(a,.5),/B/);
assert.match(group.words(b,1.5),/ขยับ/);
assert.equal(group.words(a,3),'');
group.update([b,a,c],free,.3);
assert.equal(group.dialog.lead,a);
assert.equal(group.exchanges,1);
a.node.position.z=.9;
group.update([a,b],free,1);
assert.equal(group.roles.size,0);
assert.equal(b.goal,null);
// When the same two routes cross again, give the previous responder priority.
a.node.position.z=-1;b.goal=b.path[0];
group.update([a,b],free,5);
assert.equal(group.dialog.lead,b);
group.reset();
// Only A has a reachable lay-by. Occupancy wins over task priority.
a.work=true;
group.update([a,b],(x,z)=>z<0,10);
assert.equal(group.dialog.other,a);
assert.ok(group.guide(a).point);
group.reset();
group.update([a,b],()=>false,11);
assert.equal(group.dialog.lead,a);
assert.ok(group.guide(b).speed<1);
assert.match(group.words(b,13),/ชะลอ/);
group.update([a,b],free,15);
assert.equal(group.roles.size,0);
group.reset();
b.path[0].lower=true;
group.update([a,b],free,16);
assert.equal(group.exchanges,0);
console.log('Passing, roles, dialogue, fairness, side space and expiry OK');
