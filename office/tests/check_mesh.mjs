// Intersection tests run on actual Three.js buffers, without a WebGL context.
import assert from 'node:assert/strict';
import * as T from '../ui/three.module.js';
import {intersectsMesh,actorCheck} from '../ui/mesh-contact.js';

const box=(...sizes)=>({geometry:new T.BoxGeometry(...sizes)});
const unit=box(1,1,1),pin=box(.002,.002,.002);
const move=(...v)=>new T.Matrix4().makeTranslation(...v);
function check(a,b,m,expected,name){
 assert.equal(intersectsMesh(a,b,m),expected,name);
 assert.equal(intersectsMesh(b,a,m.clone().invert()),expected,name+' reversed')
}
check(box(3,.02,.04),box(.03,4,.02),move(0,0,0),true,'edge crossing with no contained vertices');
check(box(3,.02,.04),box(.03,4,.02),move(0,0,.031),false,'thin gap');
check(pin,unit,move(.23,.399,-.2),true,'enclosed without face crossings');
check(unit,unit,move(1,0,0),false,'tangent faces');
check(unit,unit,move(.999,0,0),true,'aligned boxes');
check(unit,unit,move(0,0,0),true,'coincident boxes');
const ring={geometry:new T.TorusGeometry(.5,.05,8,30)};
check(pin,ring,move(0,0,0),false,'ring hole');
check(pin,ring,move(.5,0,0),true,'inside tube');
check(box(2,.001,.001),ring,move(0,0,0),true,'through tube');
const beam=box(3,.05,.05);
check(beam,unit,move(1.27,1.27,0).multiply(new T.Matrix4().makeRotationZ(-Math.PI/4)),false,'AABB is not proof');
const body=new T.Group(),head=new T.Group(),hat=new T.Mesh(new T.SphereGeometry(1,16,12));
body.add(head);head.add(hat);
hat.scale.set(.72,.08,.5);hat.position.y=.93;
body.scale.setScalar(.43);body.rotation.y=.5;
const rig={body,head,legs:[new T.Group(),new T.Group()],arms:[0,1].map(()=>({userData:{palm:new T.Group()}}))};
const obstacle=box(.02,.02,.02);
obstacle.geometry.computeBoundingBox();
obstacle.box=obstacle.geometry.boundingBox;
obstacle.toBody=move(.6,.93,0);
obstacle.local=obstacle.toBody.clone().invert();
const inspect=actorCheck();
body.updateWorldMatrix(true,true);
assert.match(inspect(rig,[obstacle]).collision,/accessory/);
head.visible=false;
assert.equal(inspect(rig,[obstacle]).count,0);
head.visible=true;
head.rotation.z=.45;body.updateWorldMatrix(true,true);
assert.equal(inspect(rig,[obstacle]).peak,0);
console.log('Triangle crossings, containment, hollow surfaces, accessory visibility and transforms OK');
