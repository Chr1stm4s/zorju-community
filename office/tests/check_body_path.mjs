import assert from 'node:assert/strict';
import * as T from '../ui/three.module.js';
import {capturePose,restorePose,bodyPath} from '../ui/body-path.js';
import {conflict,space} from '../ui/room-space.js';
import {Traffic} from '../ui/traffic.js';

const small=new T.BoxGeometry(.000001,.000001,.000001);
function figure(x,y,z){
 const node=new T.Group(),body=new T.Group(),head=new T.Group(),tip=new T.Mesh(small);
 node.add(body);body.add(head);head.add(tip);node.position.set(x,y,z);
 return {node,body,head,tip,arms:[],legs:[]}
}
function point(x,y,z){
 const {node}=figure(0,0,0);node.children[0].position.y=y;
 return space({node,base:0},[x,z,0])
}
// Both endpoints and the midpoint are clear. The obstacle is one micron wide.
const person=figure(-1,1,0),start=capturePose(person);
person.node.position.x=1;
const end=capturePose(person),crossing=bodyPath(start,end),pin=point(-.721389,1,0);
assert(!conflict(bodyPath(null,start),pin));
assert(!conflict(bodyPath(null,end),pin));
assert(conflict(crossing,pin));
assert(!conflict(crossing,point(-.721389,1.01,0)));
// Opposite walkers arriving at an intersection from different directions.
const other=figure(-.721389,1,-.278611),from=capturePose(other);
other.node.position.z=1.721389;
assert(conflict(crossing,bodyPath(from,capturePose(other))));
// Two nested pivots and nonuniform scaling. Check the arc, not the chord.
person.node.position.x=0;person.head.position.x=.4;person.tip.position.x=.6;
person.tip.scale.set(2,3,1);
function pose(t){
 person.body.rotation.y=t;person.head.rotation.y=t*.5;
 return capturePose(person)
}
const turn=bodyPath(pose(-.5),pose(.5));
assert(conflict(turn,point(1,1,0)));
for(let i=0;i<=100;i++){
 const actual=pose(i/100-.5);
 assert(turn.box.containsBox(actual.box))
}
// Visibility changes cannot reassign an accessory to another track.
const book=new T.Mesh(small);person.body.add(book);book.position.y=.9;
const shown=capturePose(person);
book.visible=false;
const hidden=capturePose(person);
assert.equal(bodyPath(shown,hidden).spans.length,2);
assert.equal(bodyPath(hidden,hidden).spans.length,1);
restorePose(shown);
assert(book.visible);
const a=figure(-1,1,0),b=figure(1,1,0),traffic=new Traffic();
traffic.begin([a,b],[],()=>null);
const opts={moving:false,using:true,dt:.05};
a.node.position.x=.6;
assert.equal(traffic.resolve(a,opts),'clear');
b.node.position.x=-.4;
assert.equal(traffic.resolve(b,opts),'wait');
assert.equal(b.node.position.x,1);
// A complete excursion into another actor and back in one display tick.
traffic.begin([a,b],[],()=>null);
b.node.position.x=-.4;
const intermediate=capturePose(b);
b.node.position.x=1;
assert.equal(traffic.resolve(b,{...opts,trace:[intermediate]}),'wait');
// A new arrival cannot spawn on the other employee.
const c=figure(1,1,0);
traffic.begin([a,b,c],[],()=>({x:2,z:0}));
assert.equal(c.node.position.x,2);
// A large swing whose padded chord meets a post, but the actual arc
// stays clear. Refine the interval before approving a reach.
const reach=figure(0,1,0),post=point(.65,1,0),approach=new Traffic();
reach.tip.position.x=1;
reach.body.rotation.y=-1;
approach.begin([reach],[{volume:post}],()=>null);
reach.body.rotation.y=1;
assert.equal(approach.resolve(reach,{...opts,entering:true}),'reach');
assert(!conflict(approach.reserved.get(reach),post));
// The wrist would sweep into a cabinet. The steering solver should fold
// the arm, retain the step and reserve a path clear of the cabinet.
const walker=figure(0,1,0),arm=new T.Group(),elbow=new T.Group();
walker.arms=[arm];walker.body.add(arm);arm.position.x=.33;
arm.userData.elbow=elbow;arm.add(elbow);elbow.position.y=-.29;
const palm=new T.Mesh(new T.SphereGeometry(.08));palm.position.y=-.26;elbow.add(palm);
const cabinet=point(.33,1,.55),aisle=new Traffic();
aisle.begin([walker],[{volume:cabinet}],()=>null);
arm.rotation.x=-Math.PI/2;
walker.node.position.z=.02;
assert.equal(aisle.resolve(walker,{moving:false,goal:{x:0,z:1},dt:.04}),'tuck');
assert(elbow.rotation.x<-.8);
assert.equal(walker.node.position.z,.02);
assert(!conflict(aisle.reserved.get(walker),cabinet));
console.log('Avatar paths OK: thin obstacle, simultaneous crossing, nested arc, accessories, rollback, admission and arm avoidance');
