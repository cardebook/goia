import assert from "node:assert/strict";
import {ARKIT,headPose,normalize,smooth,timeline,scores} from "./core.mjs";
assert.equal(ARKIT.length,52);assert.equal(new Set(ARKIT).size,52);
assert.equal(scores({faceBlendshapes:[{categories:[{categoryName:"jawOpen",score:.7}]}]}).jawOpen,.7);
assert.equal(normalize({jawOpen:.6},{jawOpen:.2}).jawOpen,.49999999999999994);
const p=Array.from({length:478},()=>({x:.5,y:.5,z:0}));p[33]={x:.3,y:.4};p[263]={x:.7,y:.4};p[1]={x:.55,y:.54};p[10]={x:.5,y:.2};p[152]={x:.5,y:.8};
assert(headPose(p,640,480,false).yaw>0);assert(headPose(p,640,480,true).yaw<0);
assert(smooth({jawOpen:0},{jawOpen:1},.5).jawOpen>.49);
const r=timeline([{t:10,scores:{jawOpen:.1},pose:{}},{t:11,scores:{jawOpen:.9},pose:{}}]);assert.equal(r.seconds,1);assert.deepEqual(r.channels.jawOpen,[[0,.1],[1,.9]]);console.log("FacialForge timeline and retarget math OK");
