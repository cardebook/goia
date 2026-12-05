// JS bridge of the FacialForge timeline contract: seconds, channels, time/value pairs.
export const clamp=(x,a=0,b=1)=>Math.min(b,Math.max(a,x));
export const ARKIT="browDownLeft browDownRight browInnerUp browOuterUpLeft browOuterUpRight cheekPuff cheekSquintLeft cheekSquintRight eyeBlinkLeft eyeBlinkRight eyeLookDownLeft eyeLookDownRight eyeLookInLeft eyeLookInRight eyeLookOutLeft eyeLookOutRight eyeLookUpLeft eyeLookUpRight eyeSquintLeft eyeSquintRight eyeWideLeft eyeWideRight jawForward jawLeft jawOpen jawRight mouthClose mouthDimpleLeft mouthDimpleRight mouthFrownLeft mouthFrownRight mouthFunnel mouthLeft mouthLowerDownLeft mouthLowerDownRight mouthPressLeft mouthPressRight mouthPucker mouthRight mouthRollLower mouthRollUpper mouthShrugLower mouthShrugUpper mouthSmileLeft mouthSmileRight mouthStretchLeft mouthStretchRight mouthUpperUpLeft mouthUpperUpRight noseSneerLeft noseSneerRight tongueOut".split(" ");
export function scores(result){const a=result?.faceBlendshapes?.[0]?.categories||[];return Object.fromEntries(a.filter(c=>Number.isFinite(c.score)).map(c=>[c.categoryName,clamp(c.score)]))}
export function headPose(p,w,h,mirror=true){
 if(!p||p.length<468)return {yaw:0,pitch:0,roll:0,tx:0,ty:0};
 const left=p[33],right=p[263],nose=p[1],chin=p[152],brow=p[10];const dx=(right.x-left.x)*w,dy=(right.y-left.y)*h,span=Math.max(1,Math.hypot(dx,dy));
 const midx=(left.x+right.x)/2,midy=(left.y+right.y)/2;const s=mirror?-1:1;
 return {yaw:clamp(((nose.x-midx)*w/span)*2.65*s,-.85,.85),pitch:clamp(((nose.y-midy)*h/span-.42)*2.0,-.7,.7),roll:clamp(Math.atan2(dy,dx)*s,-.7,.7),tx:clamp((midx-.5)*s*2,-.6,.6),ty:clamp(((brow.y+chin.y)/2-.5)*2,-.6,.6)};
}
export function normalize(raw,neutral={}){
 const x={};for(const k of ARKIT){const b=clamp(neutral[k]||0,0,.7),v=clamp(raw[k]||0);x[k]=clamp((v-b)/(1-b))}
 return x
}
export function relativePose(p,neutral={}){return Object.fromEntries(Object.entries(p).map(([k,v])=>[k,clamp(v-(neutral[k]||0),-.9,.9)]))}
export function smooth(previous,next,amount,dt=1/24){const a=1-Math.pow(clamp(amount,0,.92),Math.max(.25,dt*24));return Object.fromEntries(Object.entries(next).map(([k,v])=>[k,(previous[k]??v)*(1-a)+v*a]))}
export function timeline(records){
 if(records.length<2)throw Error("Enregistrez au moins deux instants.");
 const t0=records[0].t,seconds=Math.max(.001,records.at(-1).t-t0);const channels={};
 // The native plugin's known schema includes 52 ARKit names; MediaPipe has 51 non-neutral scores, plus _neutral.
 const names=ARKIT.filter(k=>records.some(r=>k in r.scores));for(const k of names)channels[k]=records.map(r=>[+(r.t-t0).toFixed(4),+clamp(r.scores[k]||0).toFixed(5)]);
 return {seconds:+seconds.toFixed(4),channels,headPose:records.map(r=>[+(r.t-t0).toFixed(4),r.pose]),source:"ABL live browser MediaPipe CPU",note:"Raw facial coefficients; use FacialForge inspect and map only supported morph targets."}
}
