import assert from "node:assert/strict";
import {associateHands,packFrame} from "./math.mjs";
const p=Array.from({length:33},()=>({x:.5,y:.5,z:0,visibility:1}));p[15]={x:.2,y:.4,z:0,visibility:1};p[16]={x:.8,y:.4,z:0,visibility:1};
const l=Array.from({length:21},()=>({x:.2,y:.4,z:0})),r=Array.from({length:21},()=>({x:.8,y:.4,z:0}));const a=associateHands({landmarks:[r,l],worldLandmarks:[r,l]},p);assert.equal(a.left.points,l);assert.equal(a.right.points,r);assert.deepEqual(associateHands({landmarks:[l]},null),{});assert.equal(packFrame(0,null,null,{}).pose,null);console.log("Anatomical wrist association, missing observations and raw export OK");

import {StablePoints,StableScores,follow} from "./stability.mjs";
const filter=new StablePoints({dead:.006,fast:.08,hold:350});
const sample=x=>[{x,y:.5,z:0,visibility:1}];
filter.update(sample(.5),0);
for(let i=1;i<=120;i++)assert.equal(filter.update(sample(.5+.003*Math.sin(i)),i*40)[0].x,.5);
assert(filter.update(sample(.8),4840)[0].x>.60);
assert(filter.update(null,4900)!==null);assert.equal(filter.update(null,5300),null);
const scores=new StableScores();for(let i=0;i<60;i++)assert.equal(scores.update({jawOpen:.013},i*40).jawOpen,0);
assert(scores.update({jawOpen:.8},2400).jawOpen>.5);
console.log("Rest jitter suppressed, voluntary motion responsive, brief dropout held");
