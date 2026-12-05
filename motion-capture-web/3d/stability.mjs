// Stabilization of measured samples, not generated motion. Times in milliseconds.
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
export function follow(previous,value,dead=.008,fast=.12,dt=42){
 if(!Number.isFinite(value))return previous;if(!Number.isFinite(previous))return value;
 const d=value-previous,m=Math.abs(d);if(m<=dead)return previous;
 const gain=clamp((m-dead)/(fast-dead),0,1),tau=145-115*gain;
 return previous+Math.sign(d)*(m-dead)*(1-Math.exp(-clamp(dt,8,120)/tau));
}
export class StablePoints{
 constructor({dead=.006,fast=.09,hold=350,confidence=.45}={}){Object.assign(this,{dead,fast,hold,confidence});this.clear()}
 clear(){this.points=null;this.last=null;this.t=null;this.validAt=[]}
 update(input,now){
  if(!input?.length)return this.last!==null&&now-this.last<=this.hold?this.points:null;
  const dt=this.t===null?42:now-this.t;this.t=now;this.last=now;
  const prev=this.points||[];
  this.points=input.map((p,i)=>{
   const q=prev[i],valid=p&&["x","y","z"].every(k=>Number.isFinite(p[k]))&&(p.visibility??1)>=this.confidence&&(p.presence??1)>=this.confidence;
   if(!valid){if(q&&now-(this.validAt[i]??-Infinity)<=this.hold)return q;return {...(p||{x:0,y:0,z:0}),visibility:0,presence:0}}
   this.validAt[i]=now;
   if(!q||(q.visibility??1)<this.confidence)return {...p};
   return {...p,x:follow(q.x,p.x,this.dead,this.fast,dt),y:follow(q.y,p.y,this.dead,this.fast,dt),z:follow(q.z,p.z,this.dead*1.35,this.fast,dt)};
  });return this.points
 }
}
export class StableScores{
 constructor(){this.clear()}
 clear(){this.values={};this.t=null}
 update(scores,now){const dt=this.t===null?42:now-this.t;this.t=now;const next={};for(const k of Object.keys({...this.values,...scores})){const fast=/^(jaw|mouth|eyeBlink)/.test(k),dead=fast?.018:.035,v=Math.max(0,(scores[k]||0)-dead);next[k]=follow(this.values[k]??0,v,fast?.012:.025,fast?.16:.22,fast?dt*2:dt);if(next[k]<dead*.55&&v===0)next[k]=0;}return this.values=next}
}
