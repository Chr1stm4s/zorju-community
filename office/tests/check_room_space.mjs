import assert from 'node:assert/strict';
import * as T from '../ui/three.module.js';
import {space,conflict} from '../ui/room-space.js';
import {furnishing} from '../ui/solids.js';
function pin(x,z,y=.5,width=.000001){
 const node=new T.Group(),p=new T.Mesh(new T.BoxGeometry(width,width,width));
 node.add(p);p.position.y=y;
 return space({base:0,node},[x,z,0])
}
function slider(keys,cycles=1,width=.000001){
 const item=new T.Group(),n=new T.Mesh(new T.BoxGeometry(width,.02,.000001));
 item.add(n);n.userData.origin=new T.Vector3(0,.5,0);
 n.geometry.computeBoundingBox();
 item.joints=new Map([[0,n]]);
 item.surfaces=[{node:n,vertices:n.geometry.attributes.position,box:n.geometry.boundingBox}];
 const motion={frames:[{ms:2000}],cycles,tracks:[{part:0,keys:keys.map(([x,z,r=0])=>[1,0,r,0,x,0,z,0,0])}]};
 return {base:0,item,spec:{motion}}
}
const origin=[0,0,0],line=slider([[60,0],[0,0]]),slide=space(line,origin);
// Crossing lasts < 10 ns of a 1 ms key and is away from the midpoint.
assert(!conflict(space(line,origin,true),pin(.1234567,0)));
assert(conflict(slide,pin(.1234567,0)));
assert(!conflict(slide,pin(.1234567,.001)));
assert(!conflict(slide,pin(.1234567,0,.6)));
assert(conflict(space(line,[1,1,1]),pin(1,.8765433)));
assert(!conflict(space(line,[1,1,1]),pin(1.1234567,1)));
// Both parked parts miss every position of the other part. Different
// animation start times can still put them at the crossing together.
assert(conflict(slide,space(slider([[0,60]]),[.26,-.23,0])));
const wheel=space(slider([[0,0,360]],1,1),origin);
assert(conflict(wheel,pin(.22,.44)));
assert(!conflict(wheel,pin(.45,.45)));
assert(!conflict(wheel,pin(.41,0,.54)));
const path=[[45,0],[55,55],[0,45]];
assert(!conflict(space(slider(path),origin),pin(.225,.225)));
assert(conflict(space(slider(path,2),origin),pin(.225,.225)));
assert(conflict(space(slider([[0,35],[40,35]]),origin),pin(.2,.175)));
assert(conflict(space(slider([[0,0]]),origin),pin(0,0,.479)));
const spec={size:'medium',use:'motion',parts:[{shape:'box',center:[0,0,0],size:[100,30,50],tilt:0,color:'#ffdd22'}],
 motion:{cycles:1,frames:[{ms:120,left:[0],right:[0]}],tracks:[{part:0,pivot:[100,0,0],keys:[[1,0,360,0,0,0,0,0,0]]}]}};
const part={base:0,item:furnishing(spec),spec};
assert(conflict(space(part,origin),pin(2,0,.2)));
assert(!conflict(space(part,origin),pin(2,0,1)));
console.log('Continuous room reservations OK: sub-frame crossing, independent clocks, rotation, vertical gap, repeat, return, passive control, offset pivot');
