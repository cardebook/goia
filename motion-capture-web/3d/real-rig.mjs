import * as T from "../vendor/three.module.mjs";
import {GLTFLoader} from "../vendor/loaders/GLTFLoader.js";
import {clamp,visible} from "./math.mjs";
const V=(x=0,y=0,z=0)=>new T.Vector3(x,y,z),Q=()=>new T.Quaternion(),Y=V(0,1,0);
const sides=[["left","Left",1],["right","Right",-1]];
const fingers=["Thumb","Index","Middle","Ring","Pinky"];
const worldQ=b=>b.getWorldQuaternion(Q());
const worldP=b=>b.getWorldPosition(V());
export class AvatarRig{
 constructor(canvas){
  this.canvas=canvas;this.renderer=new T.WebGLRenderer({canvas,antialias:true,alpha:false});this.renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,1.5));this.renderer.outputColorSpace=T.SRGBColorSpace;this.renderer.toneMapping=T.ACESFilmicToneMapping;this.renderer.toneMappingExposure=1.20;
  this.scene=new T.Scene();this.scene.background=new T.Color(0x282b3c);this.camera=new T.PerspectiveCamera(36,1,.01,40);this.angle=0;this.elevation=.02;this.zoom=1;this.view='bust';this.full=false;this.target=V();this.fitCenter=null;this.fitDistance=0;this.bodyNeutral=null;this.bodyOffset=V();this.bodyDelta=Q();this.autoFrame=false;this.fixedFrames={};this.stability=0.65;
  this.scene.add(new T.HemisphereLight(0xfff0df,0x646e8c,2.8));const key=new T.DirectionalLight(0xffeddb,2.7);key.position.set(-3,4,5);this.scene.add(key);const fill=new T.DirectionalLight(0xc9d9ff,1.4);fill.position.set(3,3,-4);this.scene.add(fill);const front=new T.DirectionalLight(0xffffff,1.2);front.position.set(0,3,7);this.scene.add(front);
  const floor=new T.Mesh(new T.CircleGeometry(4,64),new T.MeshStandardMaterial({color:0x34394d,roughness:.88}));floor.rotation.x=-Math.PI/2;floor.position.y=-.018;this.scene.add(floor);
  this.root=new T.Group();this.scene.add(this.root);this.bones=new Map();this.rest=new Map();this.morphs=[];this.expr={};this.neutralMatrix=null;this.neutralHead=null;this.headQ=Q();this.pose=null;this.hands={};this.arms={};this.legs={};this.debug=false;this.ready=false;this.poseVisible=false;
  this.controls();this.resize();this.observer=new ResizeObserver(()=>this.resize());this.observer.observe(canvas.parentElement);
  this.loaded=this.load(); // no procedural fallback: fail explicitly if model cannot load.
 }
 async load(){
  const gltf=await new GLTFLoader().loadAsync(new URL("../avatars/aarav.glb",import.meta.url).href);this.model=gltf.scene;this.root.add(this.model);
  this.model.traverse(o=>{if(o.isBone)this.bones.set(o.name,o);if(o.isMesh){o.frustumCulled=false;if(o.morphTargetDictionary&&o.morphTargetInfluences)this.morphs.push(o);}});
  const b=new T.Box3().setFromObject(this.model);const size=b.getSize(V()),center=b.getCenter(V());if(size.y<.01||!this.bones.has("Head"))throw Error("Rig humain invalide");
  this.model.scale.multiplyScalar(1.78/size.y);this.model.updateMatrixWorld(true);const box=new T.Box3().setFromObject(this.model);const mid=box.getCenter(V());this.model.position.add(V(-mid.x,-box.min.y,-mid.z));this.model.updateMatrixWorld(true);
  for(const [name,bone] of this.bones){this.rest.set(name,{q:bone.quaternion.clone(),p:bone.position.clone(),world:worldQ(bone)});}
  this.head=this.bones.get("Head");this.neck=this.bones.get("Neck");
  // Detect front orientation from the anatomical shoulders; correct imported backward-facing assets.
  const l=worldP(this.bones.get("LeftArm")),r=worldP(this.bones.get("RightArm"));if(l.x<r.x){this.root.rotation.y=Math.PI;this.root.updateMatrixWorld(true);for(const [n,bone] of this.bones)this.rest.get(n).world=worldQ(bone)}
  for(const [side,prefix,sign] of sides){
   this.arms[side]={observed:false,targetB:V(sign*.5,-.35,0),targetC:V(sign*.3,-.4,.15),a:V(),b:V(),c:V()};
   this.legs[side]={observed:false};
  }
  this.root.updateMatrixWorld(true);this.modelBounds=new T.Box3().setFromObject(this.model);this.headRest=worldP(this.head);this.hipRest=worldP(this.bones.get("Hips"));this.shoulderRest=worldP(this.bones.get("LeftArm")).add(worldP(this.bones.get("RightArm"))).multiplyScalar(.5);this.rootRest=this.root.position.clone();this.rootRestQ=this.root.quaternion.clone();this.palmRest={};for(const [side,prefix] of sides){const b=this.bones.get(prefix+"Hand"),m=this.bones.get(prefix+"HandMiddle1"),i=this.bones.get(prefix+"HandIndex1"),k=this.bones.get(prefix+"HandPinky1");const o=worldP(b),inv=worldQ(b).invert(),local=n=>worldP(n).sub(o).applyQuaternion(inv);this.palmRest[prefix]=this.basis(local(m),local(i).sub(local(k)));}
  this.skeleton=new T.SkeletonHelper(this.model);this.skeleton.visible=false;this.scene.add(this.skeleton);
  this.ready=true;const originalView=this.view;for(const view of ["face","bust","full"]){this.view=view;const f=this.framing();if(view==="bust"){f.half.x=Math.max(f.half.x,.69);f.half.y+=.10;}else if(view==="full"){f.half.x=Math.max(f.half.x,.90);f.half.y+=.08;}else{f.half.x+=.035;f.half.y+=.045;}this.fixedFrames[view]=f;}this.view=originalView;this.render();
  const names=new Set(this.morphs.flatMap(o=>Object.keys(o.morphTargetDictionary)));
  this.report={bones:this.bones.size,morphNames:[...names],meshes:this.morphs.length};return this.report
 }
 resize(){const r=this.canvas.parentElement.getBoundingClientRect();this.renderer.setSize(Math.max(2,Math.round(r.width)),Math.max(2,Math.round(r.height)),false);this.camera.aspect=Math.max(2,r.width)/Math.max(2,r.height);this.camera.updateProjectionMatrix();this.render()}
 controls(){let drag=null;this.canvas.addEventListener("pointerdown",e=>{drag=[e.clientX,e.clientY];this.canvas.setPointerCapture(e.pointerId)});this.canvas.addEventListener("pointermove",e=>{if(!drag)return;this.angle+=(drag[0]-e.clientX)*.009;this.elevation=clamp(this.elevation+(e.clientY-drag[1])*.007,-.45,.7);drag=[e.clientX,e.clientY]});this.canvas.addEventListener("pointerup",()=>drag=null);this.canvas.addEventListener("pointercancel",()=>drag=null);this.canvas.addEventListener("wheel",e=>{e.preventDefault();this.zoom=clamp(this.zoom*Math.exp(e.deltaY*.001),.65,1.9)},{passive:false})}
 setView(view){this.view=view===true?"full":view===false?"bust":view;this.full=this.view==="full";this.resetView()}
 resetView(){this.angle=0;this.elevation=.02;this.zoom=1;this.fitCenter=null;this.fitDistance=0}
 basis(y,x){y=y.clone().normalize();x=x.clone().addScaledVector(y,-x.dot(y)).normalize();const z=x.clone().cross(y).normalize();if(z.lengthSq()<.5)return null;return Q().setFromRotationMatrix(new T.Matrix4().makeBasis(x,y,z))}
 calibrateBody(p,w){this.bodyNeutral=this.measureBody(p,w);this.bodyOffset.set(0,0,0);this.bodyDelta.identity()}
 measureBody(p,w){
  if(!p||![11,12].every(i=>visible(p,i,.38)))return null;
  const src=w?.length===33?w:p,pt=i=>V(src[i].x,-src[i].y,-src[i].z),sL=pt(11),sR=pt(12),shoulders=sL.clone().add(sR).multiplyScalar(.5);
  const x=sL.clone().sub(sR);if(x.lengthSq()<.001)return null;
  const hasHips=[23,24].every(i=>visible(p,i,.45));const hips=hasHips?pt(23).add(pt(24)).multiplyScalar(.5):null;
  const up=hips?shoulders.clone().sub(hips):Y.clone();const q=this.basis(up,x);if(!q)return null;
  const center=V((p[11].x+p[12].x)/2,(p[11].y+p[12].y)/2,0),width=Math.max(.06,Math.hypot(p[11].x-p[12].x,p[11].y-p[12].y));const hipQ=hasHips?this.basis(up,pt(23).sub(pt(24))):null;
  return {q,hipQ,center,width,hasHips}
 }
 setNeutral(matrix){this.neutralMatrix=matrix?.length===16?this.rotation(matrix):null;if(!matrix){this.bodyNeutral=null;this.bodyOffset.set(0,0,0);this.bodyDelta.identity()}}
 rotation(m){return new T.Matrix4().extractRotation(new T.Matrix4().fromArray(m))}
 faceInput(scores,pose,matrix,alpha){
  for(const k of Object.keys({...this.expr,...scores})){const fast=/^(eyeBlink|jaw|mouth)/.test(k);const a=fast?Math.max(alpha,.68):alpha;const val=clamp(scores[k]||0);this.expr[k]=(this.expr[k]||0)*(1-a)+val*a}
  let desired=Q().setFromEuler(new T.Euler(-(pose.pitch||0),pose.yaw||0,-(pose.roll||0),"YXZ"));
  if(matrix?.length===16&&matrix.every(Number.isFinite)){
   let rot=this.rotation(matrix);if(this.neutralMatrix)rot.multiply(this.neutralMatrix.clone().invert());
   const e=new T.Euler().setFromRotationMatrix(rot,"YXZ");
   if(Number.isFinite(e.x)&&Math.abs(e.x)<1.3&&Math.abs(e.y)<1.55&&Math.abs(e.z)<1.4)desired.setFromEuler(new T.Euler(clamp(e.x,-.75,.75),clamp(-e.y,-1.15,1.15),clamp(-e.z,-.75,.75),"YXZ"));
  }
  this.stableQ(this.headQ,desired,alpha,.020,.20);
 }
 poseInput(p,w,alpha){this.poseVisible=!!(p&&visible(p,11)&&visible(p,12));this.pose=this.poseVisible?{p,w}:null;}
 handsInput(h){this.hands=h||{};}
 stableQ(current,desired,alpha,dead=.028,fast=.27){const angle=current.angleTo(desired);if(angle<=dead)return;const gain=clamp((angle-dead)/(fast-dead),0,1);const a=Math.min(1,Math.max(0,alpha)*(.28+.72*gain));current.slerp(desired,a*(1-dead/angle));}
 resetBone(name,alpha){const b=this.bones.get(name),r=this.rest.get(name);if(b&&r)b.quaternion.slerp(r.q,alpha)}
 aim(name,childName,direction,alpha){
  const bone=this.bones.get(name),child=this.bones.get(childName),r=this.rest.get(name);if(!bone||!child||!r||!direction||direction.lengthSq()<.001)return;
  // Rest local child direction transformed by the bone's rest orientation. Solve in parent coordinates.
  bone.parent.updateWorldMatrix(true,false);const parent=worldQ(bone.parent),target=direction.clone().normalize().applyQuaternion(parent.clone().invert());
  const localAxis=child.position.clone().normalize().applyQuaternion(r.q);
  if(localAxis.lengthSq()<.001)return;const desired=Q().setFromUnitVectors(localAxis,target).multiply(r.q);
  this.stableQ(bone.quaternion,desired,alpha,.028,.25);bone.updateWorldMatrix(false,true);
 }
 palm(prefix,hp,alpha){
  const bone=this.bones.get(prefix+"Hand"),mid=this.bones.get(prefix+"HandMiddle1"),idx=this.bones.get(prefix+"HandIndex1"),pink=this.bones.get(prefix+"HandPinky1");if(!bone||!mid||!idx||!pink)return;
  const a=this.palmRest[prefix],b=this.basis(hp[9].clone().sub(hp[0]),hp[5].clone().sub(hp[17]));if(!a||!b)return;
  const target=worldQ(bone.parent).invert().multiply(b).multiply(a.clone().invert());this.stableQ(bone.quaternion,target,alpha,.045,.30);bone.updateWorldMatrix(false,true)
 }
 orient(name,delta,alpha){const b=this.bones.get(name),r=this.rest.get(name);if(!b||!r)return;const par=worldQ(b.parent),local=par.clone().invert().multiply(delta).multiply(par).multiply(r.q);this.stableQ(b.quaternion,local,alpha,.018,.20);b.updateWorldMatrix(false,true)}
 update(dt,alpha){
  if(!this.ready)return;
  const e=this.expr;for(const mesh of this.morphs)for(const [name,i] of Object.entries(mesh.morphTargetDictionary)){const gain=this.expressionGain??1.15;let v=clamp((e[name]||0)*(name.startsWith("eyeBlink")?Math.min(gain,1.20):gain));if(name==="mouthClose")v=Math.min(v,clamp((e.jawOpen||0)*gain));mesh.morphTargetInfluences[i]=v}
  const data=this.pose;
  let p=data?.p,src=data?.w?.length===33?data.w:p;
  const pt=i=>V(src[i].x,-src[i].y,-src[i].z),dir=(a,b)=>pt(b).sub(pt(a)).normalize();
  // World axes are converted to avatar-facing axes; no dependence on display mirror.
  const measured=this.measureBody(p,data?.w);
  let desiredBody=Q(),desiredHip=Q(),shift=V();
  if(measured){
   if(!this.bodyNeutral)this.bodyNeutral=measured;
   const n=this.bodyNeutral;
   desiredBody=measured.q.clone().multiply(n.q.clone().invert());
   if(measured.hipQ&&n.hipQ)desiredHip=measured.hipQ.clone().multiply(n.hipQ.clone().invert());else desiredHip=Q().slerp(desiredBody,.32);
   const ratio=n.width/Math.max(.06,measured.width);
   shift.set(clamp((measured.center.x-n.center.x)/n.width*.48,-.48,.48),clamp(-(measured.center.y-n.center.y)/n.width*.48,-.32,.32),clamp((1-ratio)*.65,-.35,.35));
  }
  const motion=this.motionGain??1,limit=q=>{const a=new T.Euler().setFromQuaternion(q,"YXZ");return Q().setFromEuler(new T.Euler(clamp(Math.sign(a.x)*Math.max(0,Math.abs(a.x)-.028)*motion,-.48,.48),clamp(Math.sign(a.y)*Math.max(0,Math.abs(a.y)-.035)*motion,-.85,.85),clamp(Math.sign(a.z)*Math.max(0,Math.abs(a.z)-.028)*motion,-.48,.48),"YXZ"))};
  this.stableQ(this.bodyDelta,limit(desiredBody),alpha,.025,.22);shift.multiplyScalar(motion);for(const k of ["x","y","z"]){const d=shift[k]-this.bodyOffset[k],dead=k==="z"?.035:.018;if(Math.abs(d)>dead)this.bodyOffset[k]+=Math.sign(d)*(Math.abs(d)-dead)*alpha*.48;}
  this.root.position.copy(this.rootRest).add(this.bodyOffset);
  this.root.quaternion.copy(this.rootRestQ);this.root.updateMatrixWorld(true);
  this.orient("Hips",Q().slerp(limit(desiredHip),.65),alpha);
  for(const [name,weight] of [["Spine",.26],["Spine1",.32],["Spine2",.42]])this.orient(name,Q().slerp(this.bodyDelta,weight),alpha);
  // Keep the head's observed world rotation independent of accumulated torso rotation.
  const neck=this.bones.get("Neck"),head=this.bones.get("Head");
  this.orient("Neck",Q().slerp(this.bodyDelta.clone().invert().multiply(this.headQ),.22),alpha);
  if(head){head.parent.updateWorldMatrix(true,false);const q=worldQ(head.parent).invert().multiply(this.headQ).multiply(this.rest.get("Head").world);this.stableQ(head.quaternion,q,Math.max(alpha,.35),.014,.18);head.updateWorldMatrix(false,true)}
  
  for(const [side,prefix,sign] of sides){
   const ids=side==="left"?[11,13,15,23,25,27,31]:[12,14,16,24,26,28,32], [s,el,wr,hip,k,ank,toe]=ids;
   const arm=this.arms[side],leg=this.legs[side];const good=p&&[s,el,wr].every(i=>visible(p,i,.45));
   if(p&&visible(p,s,.38)&&visible(p,el,.38)){if(this.bones.has(prefix+"Shoulder")){const rest=this.rest.get(prefix+"Shoulder"),b=this.bones.get(prefix+"Shoulder");if(rest&&b){const shoulderTilt=clamp((p[side==="left"?12:11].y-p[s].y)*2,-.25,.25);this.orient(prefix+"Shoulder",Q().setFromAxisAngle(V(0,0,1),shoulderTilt*sign),alpha)}}this.aim(prefix+"Arm",prefix+"ForeArm",dir(s,el),Math.max(alpha,.25));if(visible(p,wr,.36))this.aim(prefix+"ForeArm",prefix+"Hand",dir(el,wr),Math.max(alpha,.25));else this.resetBone(prefix+"ForeArm",alpha*.35)}
   else if(arm.observed){this.aim(prefix+"Arm",prefix+"ForeArm",arm.targetB,alpha);this.aim(prefix+"ForeArm",prefix+"Hand",arm.targetC,alpha)}
   else{this.resetBone(prefix+"Arm",alpha*.55);this.resetBone(prefix+"ForeArm",alpha*.55)}
   if(p&&[hip,k,ank].every(i=>visible(p,i,.5))){this.aim(prefix+"UpLeg",prefix+"Leg",dir(hip,k),alpha);this.aim(prefix+"Leg",prefix+"Foot",dir(k,ank),alpha);if(visible(p,toe)&&this.bones.has(prefix+"ToeBase"))this.aim(prefix+"Foot",prefix+"ToeBase",dir(ank,toe),alpha)}
   else{for(const n of ["UpLeg","Leg","Foot"])this.resetBone(prefix+n,alpha*.45)}
   const h=this.hands[side]?.world;
   if(good&&h?.length===21){
    const hp=h.map(q=>V(q.x,-q.y,-q.z)),hd=(a,b)=>hp[b].clone().sub(hp[a]).normalize();
    this.palm(prefix,hp,Math.max(alpha,.32));
    for(let i=0;i<5;i++){for(let j=0;j<2;j++){const bone=prefix+"Hand"+fingers[i]+(j+1),child=prefix+"Hand"+fingers[i]+(j+2),base=1+i*4+j;this.aim(bone,child,hd(base,base+1),Math.max(alpha,.32))}const end=prefix+"Hand"+fingers[i]+"3",b=this.bones.get(end);if(b){const child=b.children.find(x=>x.isBone);if(child)this.aim(end,child.name,hd(3+i*4,4+i*4),Math.max(alpha,.32));else{const r=this.rest.get(end),a=hd(2+i*4,3+i*4),c=hd(3+i*4,4+i*4);const q=Q().setFromUnitVectors(a,c),par=worldQ(b.parent);this.stableQ(b.quaternion,par.clone().invert().multiply(q).multiply(par).multiply(r.q),Math.max(alpha,.32),.04,.28)}}}
   }else{this.resetBone(prefix+"Hand",alpha*.65);for(const f of fingers)for(let j=1;j<=3;j++)this.resetBone(prefix+"Hand"+f+j,alpha*.65)}
  }
  this.skeleton.visible=this.debug;
 }
 framing(){
  const bounds=this.modelBounds;if(!bounds)return {center:V(0,1.3,0),half:V(.65,.65,.4)};
  const h=bounds.max.y-bounds.min.y,head=worldP(this.head),hip=worldP(this.bones.get("Hips")),shoulder=worldP(this.bones.get("LeftArm")).add(worldP(this.bones.get("RightArm"))).multiplyScalar(.5);
  const top=head.y+Math.max(.13,(bounds.max.y-this.headRest.y))+.035;
  if(this.view==="face"){const bottom=head.y-h*.095;return {center:V(head.x,(top+bottom)/2,head.z),half:V(h*.155,(top-bottom)/2,h*.14)}}
  const pts=[];
  for(const side of ["Left","Right"])for(const name of ["Arm","ForeArm","Hand","HandMiddle3","HandIndex3","HandPinky3","HandThumb3"])pts.push(worldP(this.bones.get(side+name)));
  if(this.view==="full")for(const side of ["Left","Right"])for(const name of ["UpLeg","Leg","Foot","ToeBase"])if(this.bones.has(side+name))pts.push(worldP(this.bones.get(side+name)));
  const bottom=this.view==="full"?Math.min(bounds.min.y+this.bodyOffset.y,...pts.map(p=>p.y))-.13:Math.min(hip.y-h*.11,...pts.map(p=>p.y))-.10;
  const box=new T.Box3().setFromPoints([...pts,V(head.x,top,head.z),V(shoulder.x-h*.24,bottom,shoulder.z-h*.16),V(shoulder.x+h*.24,bottom,shoulder.z+h*.16)]);
  box.expandByScalar(.10);const center=box.getCenter(V()),half=box.getSize(V()).multiplyScalar(.5);return {center,half}
 }
 render(){
  
  let {center,half}=(!this.autoFrame&&this.fixedFrames[this.view])||this.framing();
  if(this.identityActive&&this.view==="bust"&&this.ready){const h=this.headRest.clone(),s=this.shoulderRest.clone(),d=Math.max(.12,h.distanceTo(s)),w=worldP(this.bones.get("LeftArm")).distanceTo(worldP(this.bones.get("RightArm")));center=h.clone().lerp(s,.66);center.y-=d*.21;half=V(Math.max(w*.65,d*1.25),d*1.55,d*.6);}

  // Fit a conservative projected bounding box; adjust to actual viewport aspect and orbit.
  const radial=Math.hypot(half.x,half.z),vertical=half.y*Math.cos(this.elevation)+radial*Math.abs(Math.sin(this.elevation)),depth=radial*Math.cos(this.elevation)+half.y*Math.abs(Math.sin(this.elevation));
  const tan=Math.tan(T.MathUtils.degToRad(this.camera.fov/2)),aspect=Math.max(.25,this.camera.aspect),distance=(Math.max(vertical/tan,radial/(tan*aspect))*1.13+depth)*this.zoom;
  if(!this.fitCenter||!this.autoFrame){this.fitCenter=center.clone();this.fitDistance=distance}else{const delta=center.clone().sub(this.fitCenter);if(delta.length()>.08)this.fitCenter.addScaledVector(delta,.035);if(distance>this.fitDistance*1.10)this.fitDistance+=(distance-this.fitDistance)*.055;else if(distance<this.fitDistance*.78)this.fitDistance+=(distance-this.fitDistance)*.008}
  this.target.copy(this.fitCenter);const d=this.fitDistance,ce=Math.cos(this.elevation);
  this.camera.position.copy(this.target).add(V(Math.sin(this.angle)*d*ce,Math.sin(this.elevation)*d,Math.cos(this.angle)*d*ce));this.camera.lookAt(this.target);this.renderer.render(this.scene,this.camera);
 }
}
