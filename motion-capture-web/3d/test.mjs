import assert from "node:assert/strict";
import {associateHands,packFrame} from "./math.mjs";
const p=Array.from({length:33},()=>({x:.5,y:.5,z:0,visibility:1}));p[15]={x:.2,y:.4,z:0,visibility:1};p[16]={x:.8,y:.4,z:0,visibility:1};
const l=Array.from({length:21},()=>({x:.2,y:.4,z:0})),r=Array.from({length:21},()=>({x:.8,y:.4,z:0}));const a=associateHands({landmarks:[r,l],worldLandmarks:[r,l]},p);assert.equal(a.left.points,l);assert.equal(a.right.points,r);assert.deepEqual(associateHands({landmarks:[l]},null),{});assert.equal(packFrame(0,null,null,{}).pose,null);console.log("Anatomical wrist association, missing observations and raw export OK");
