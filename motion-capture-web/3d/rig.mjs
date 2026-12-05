import * as T from "../vendor/three.module.mjs";
import {clamp,visible} from "./math.mjs";
const V=(x=0,y=0,z=0)=>new T.Vector3(x,y,z),Y=V(0,1,0);
const material=(color,roughness=.64,metalness=0)=>new T.MeshStandardMaterial({color,roughness,metalness});
const skin=material(0xf5bd92),skinDark=material(0xc8876d),hair=material(0x302a44),shirt=material(0x7187c7),trim=material(0xabb9e9),pants=material(0x2d3f61),shoe=material(0x20283f),white=material(0xfff7e7),iris=material(0x428c98,.35),black=material(0x151d2b,.38),lip=material(0xb96069),cavity=material(0x562b40),tongue=material(0xe98e9a),gold=material(0xf3cb87);
const sphere=new T.SphereGeometry(1,32,24),cylinder=new T.CylinderGeometry(1,1,1,20),roundCyl=new T.CapsuleGeometry(1,1,6,16);
function ell(parent,m,x,y,z,sx,sy,sz){const a=new T.Mesh(sphere,m);a.position.set(x,y,z);a.scale.set(sx,sy,sz);parent.add(a);return a}
function group(parent,x=0,y=0,z=0){const g=new T.Group();g.position.set(x,y,z);parent.add(g);return g}
function limb(parent,m,r1,r2){const a=new T.Mesh(new T.CylinderGeometry(r2,r1,1,24),m);parent.add(a);return a}
function link(obj,a,b){const d=b.clone().sub(a);obj.position.copy(a).addScaledVector(d,.5);obj.quaternion.setFromUnitVectors(Y,d.clone().normalize());obj.scale.y=Math.max(.001,d.length());}
function setPoint(o,p){o.position.copy(p)}
function ring(parent,mat,r,t,x,y,z){const m=new T.Mesh(new T.TorusGeometry(r,t,12,48),mat);m.position.set(x,y,z);parent.add(m);return m}
function tube(parent,mat,count=33){const geom=new T.BufferGeometry(),pos=new Float32Array(count*8*3),indices=[];for(let i=0;i<count-1;i++)for(let j=0;j<8;j++){const a=i*8+j,b=i*8+(j+1)%8;indices.push(a,b,a+8,b,b+8,a+8)}geom.setAttribute("position",new T.BufferAttribute(pos,3));geom.setIndex(indices);const obj=new T.Mesh(geom,mat);obj.frustumCulled=false;parent.add(obj);return {obj,geom,count}}
function updateTube(t,points,r){const p=t.geom.attributes.position;for(let i=0;i<t.count;i++){const a=points[i],d=points[Math.min(t.count-1,i+1)].clone().sub(points[Math.max(0,i-1)]).normalize(),n=V(-d.y,d.x,0).normalize(),bin=d.clone().cross(n).normalize();for(let j=0;j<8;j++){const q=a.clone().addScaledVector(n,Math.cos(j*Math.PI/4)*r).addScaledVector(bin,Math.sin(j*Math.PI/4)*r);p.setXYZ(i*8+j,q.x,q.y,q.z)}}p.needsUpdate=true;t.geom.computeVertexNormals()}
export class AvatarRig{
 constructor(canvas){
  this.canvas=canvas;this.renderer=new T.WebGLRenderer({canvas,antialias:true,alpha:false,preserveDrawingBuffer:false});this.renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,1.5));this.renderer.outputColorSpace=T.SRGBColorSpace;this.renderer.toneMapping=T.ACESFilmicToneMapping;this.renderer.toneMappingExposure=1.17;
  this.scene=new T.Scene();this.scene.background=new T.Color(0x27283e);this.scene.fog=new T.Fog(0x27283e,15,32);
  this.camera=new T.PerspectiveCamera(36,1,.05,60);this.angle=0;this.elevation=.10;this.zoom=1;this.full=false;this.target=V(0,2.1,0);
  this.scene.add(new T.HemisphereLight(0xfff1de,0x414667,2.1));const key=new T.DirectionalLight(0xffe6d3,3.0);key.position.set(-4,7,5);this.scene.add(key);const fill=new T.DirectionalLight(0x9cadff,1.8);fill.position.set(4,4,-3);this.scene.add(fill);
  const floor=new T.Mesh(new T.CircleGeometry(5,72),material(0x373951));floor.rotation.x=-Math.PI/2;floor.position.y=-.065;this.scene.add(floor);const pedestal=new T.Mesh(new T.CylinderGeometry(1.34,1.42,.10,72),material(0x44475f));pedestal.position.y=-.025;this.scene.add(pedestal);
  this.root=group(this.scene);this.body=group(this.root,0,1.72,0);this.torso=ell(this.body,shirt,0,.39,0,.59,.65,.29);ell(this.body,trim,0,.88,.015,.25,.085,.24);ell(this.body,pants,0,-.045,0,.42,.24,.25);
  this.neck=ell(this.body,skin,0,1.00,0,.16,.25,.15);this.head=group(this.body,0,1.30,0);
  this.face=ell(this.head,skin,0,.26,0,.52,.62,.47);
  this.chin=ell(this.head,skin,0,-.045,.047,.36,.28,.35);
  for(const s of [-1,1]){ell(this.head,skin,s*.50,.20,0,.12,.19,.105);ell(this.head,skinDark,s*.55,.20,.068,.045,.10,.035);}
  ell(this.head,hair,0,.61,-.045,.555,.33,.495);
  // Individual sculpted locks wrap around the skull, all true 3D geometry.
  for(let i=0;i<8;i++){const a=-1.05+i*.30;const h=ell(this.head,hair,.37*Math.sin(a),.68+.06*Math.cos(a*2),.34*Math.cos(a),.19,.18,.19);h.rotation.z=-a*.48}
  ell(this.head,hair,-.25,.60,.34,.28,.16,.15).rotation.z=.34;
  ell(this.head,skin,0,.21,.466,.086,.14,.112);ell(this.head,skinDark,-.049,.135,.535,.026,.016,.018);ell(this.head,skinDark,.049,.135,.535,.026,.016,.018);
  this.eyes=[];this.brows=[];for(const sign of [-1,1]){
   const eye=group(this.head,sign*.205,.37,.407);eye.rotation.y=sign*.23;
   const scl=ell(eye,white,0,0,0,.142,.094,.081),pupil=group(eye,0,0,.058);ell(pupil,iris,0,0,.018,.062,.066,.029);ell(pupil,black,0,0,.040,.030,.037,.015);ell(pupil,white,-.016,.025,.052,.012,.014,.008);
   const upper=ell(eye,skin,0,.087,.015,.146,.039,.079),lower=ell(eye,skin,0,-.087,.015,.146,.029,.075);
   const brow=ell(this.head,hair,sign*.205,.52,.416,.146,.034,.038);brow.rotation.z=-sign*.10;
   this.eyes.push({eye,scl,pupil,upper,lower,sign});this.brows.push(brow)
  }
  this.mouth=group(this.head,0,.032,.438);this.open=ell(this.mouth,cavity,0,0,0,.16,.015,.025);this.teeth=ell(this.mouth,white,0,.019,.018,.135,.016,.016);this.tongue=ell(this.mouth,tongue,0,-.025,.014,.095,.023,.013);this.upperLip=tube(this.mouth,lip);this.lowerLip=tube(this.mouth,lip);
  this.cheeks=[ell(this.head,skin,-.29,.135,.36,.13,.115,.10),ell(this.head,skin,.29,.135,.36,.13,.115,.10)];
  this.arms={};this.legs={};this.fingers={};
  for(const [side,sign] of [["left",1],["right",-1]]){
   const shoulder=V(sign*.56,.70,0),elbow=V(sign*.82,.15,0),wrist=V(sign*.88,-.37,.04);
   this.arms[side]={a:shoulder,b:elbow,c:wrist,targetB:elbow.clone(),targetC:wrist.clone(),j0:ell(this.body,shirt,0,0,0,.175,.175,.175),j1:ell(this.body,skin,0,0,0,.115,.115,.115),j2:ell(this.body,skin,0,0,0,.08,.08,.08),upper:limb(this.body,shirt,.145,.115),fore:limb(this.body,skin,.113,.077),sleeve:limb(this.body,trim,.152,.135)};
   const palm=group(this.body);ell(palm,skin,0,-.085,0,.104,.128,.052);
   const bones=[];for(let f=0;f<5;f++){const chain=[];for(let j=0;j<3;j++)chain.push({bone:limb(palm,skin,f===0?.033:.026,j===2?.018:.023),joint:ell(palm,skin,0,0,0,.025,.025,.025)});bones.push(chain)}
   this.fingers[side]={palm,bones,sign,points:null,last:0,q:new T.Quaternion(),local:Array.from({length:5},()=>Array.from({length:4},()=>V()))};
   const hip=V(sign*.23,-.10,0),knee=V(sign*.26,-.77,0),ankle=V(sign*.28,-1.47,0);
   this.legs[side]={a:hip,b:knee,c:ankle,targetB:knee.clone(),targetC:ankle.clone(),j0:ell(this.body,pants,0,0,0,.18,.18,.18),j1:ell(this.body,pants,0,0,0,.13,.13,.13),upper:limb(this.body,pants,.17,.13),fore:limb(this.body,pants,.12,.095),foot:ell(this.body,shoe,0,0,0,.13,.115,.26)};
  }
  this.skeleton=new T.Group();this.scene.add(this.skeleton);this.debugLines=[];for(let i=0;i<8;i++){const mesh=new T.Mesh(new T.CylinderGeometry(.018,.018,1,8),new T.MeshBasicMaterial({color:0x65ffca,depthTest:false,transparent:true,opacity:.9}));mesh.renderOrder=10;this.skeleton.add(mesh);this.debugLines.push(mesh)}
  this.expr={};this.headPose={yaw:0,pitch:0,roll:0};this.neutralMatrix=null;this.lastMatrix=null;this.bodyTurn=0;this.bodyPitch=0;this.bodyRoll=0;this.rootOffset=0;this.debug=false;
  this.poseVisible=false;this.handsVisible={left:false,right:false};this.resize();this.observer=new ResizeObserver(()=>this.resize());this.observer.observe(canvas.parentElement);this.controls();this.update(1/24,.5);this.render()
 }
 resize(){const r=this.canvas.parentElement.getBoundingClientRect();const w=Math.max(2,Math.round(r.width)),h=Math.max(2,Math.round(r.height));this.renderer.setSize(w,h,false);this.camera.aspect=w/h;this.camera.updateProjectionMatrix();this.render()}
 controls(){let drag=null;this.canvas.addEventListener("pointerdown",e=>{drag=[e.clientX,e.clientY];this.canvas.setPointerCapture(e.pointerId)});this.canvas.addEventListener("pointermove",e=>{if(!drag)return;this.angle+=(drag[0]-e.clientX)*.009;this.elevation=clamp(this.elevation+(e.clientY-drag[1])*.007,-.45,.7);drag=[e.clientX,e.clientY]});this.canvas.addEventListener("pointerup",()=>drag=null);this.canvas.addEventListener("pointercancel",()=>drag=null);this.canvas.addEventListener("wheel",e=>{e.preventDefault();this.zoom=clamp(this.zoom*Math.exp(e.deltaY*.001),.65,1.8)},{passive:false})}
 setView(full){this.full=full;this.resetView()}
 resetView(){this.angle=0;this.elevation=.09;this.zoom=1}
 setNeutral(matrix){this.neutralMatrix=matrix?new T.Matrix4().fromArray(matrix):null}
 faceInput(scores,pose,matrix,alpha){
  for(const k of Object.keys({...this.expr,...scores}))this.expr[k]=(this.expr[k]||0)*(1-alpha)+(scores[k]||0)*alpha;
  let desired=new T.Quaternion().setFromEuler(new T.Euler(-(pose.pitch||0),pose.yaw||0,-(pose.roll||0),"YXZ"));
  if(matrix?.length===16&&matrix.every(Number.isFinite)){
   // MediaPipe facial matrix is column-major; remove translation and scale. Neutral calibration is optional.
   const m=new T.Matrix4().fromArray(matrix),rot=new T.Matrix4().extractRotation(m);if(this.neutralMatrix){const n=new T.Matrix4().extractRotation(this.neutralMatrix);rot.premultiply(n.invert())}
   const q=new T.Quaternion().setFromRotationMatrix(rot).normalize();const e=new T.Euler().setFromQuaternion(q,"YXZ");
   if(Number.isFinite(e.x)&&Math.abs(e.x)<1.3&&Math.abs(e.y)<1.55&&Math.abs(e.z)<1.4)desired.setFromEuler(new T.Euler(clamp(e.x,-.75,.75),clamp(-e.y,-1.15,1.15),clamp(-e.z,-.75,.75),"YXZ"))
  }
  this.head.quaternion.slerp(desired,alpha)
 }
 poseInput(p,w,alpha){
  this.poseVisible=!!(p&&visible(p,11)&&visible(p,12));
  if(!this.poseVisible){for(const a of Object.values(this.arms))a.observed=false;for(const l of Object.values(this.legs))l.observed=false;this.bodyTurn*=1-alpha;this.bodyPitch*=1-alpha;this.bodyRoll*=1-alpha;return;}
  // World axes from MediaPipe: image-right, down, away; avatar front is +Z.
  const source=w?.length===33?w:p;
  const point=i=>V(source[i].x,-source[i].y,-source[i].z);
  const dir=(a,b)=>point(b).sub(point(a)).normalize();
  const shoulders=point(11).sub(point(12));this.bodyTurn+=(clamp(Math.atan2(-shoulders.z,Math.abs(shoulders.x)),-.8,.8)-this.bodyTurn)*alpha;
  const shoulderMid=point(11).add(point(12)).multiplyScalar(.5);
  if(visible(p,23)&&visible(p,24)){const hips=point(23).add(point(24)).multiplyScalar(.5),d=shoulderMid.clone().sub(hips);this.bodyRoll+=(clamp(Math.atan2(-d.x,d.y),-.35,.35)-this.bodyRoll)*alpha;this.bodyPitch+=(clamp(Math.atan2(d.z,d.y),-.4,.4)-this.bodyPitch)*alpha}
  // Anatomical direction retargeting at fixed avatar bone lengths, not reconstructed metric positions.
  const inv=new T.Quaternion().setFromEuler(new T.Euler(this.bodyPitch,this.bodyTurn,this.bodyRoll,"YXZ")).invert();
  for(const [side,idx] of [["left",[11,13,15,23,25,27]],["right",[12,14,16,24,26,28]]]){
   const a=this.arms[side],l=this.legs[side];const [s,e,h,hip,k,ank]=idx;
   if([s,e,h].every(i=>visible(p,i))){a.targetB.copy(a.a).addScaledVector(dir(s,e).applyQuaternion(inv),.57);a.targetC.copy(a.targetB).addScaledVector(dir(e,h).applyQuaternion(inv),.55);a.observed=true}else a.observed=false;
   if([hip,k,ank].every(i=>visible(p,i))){l.targetB.copy(l.a).addScaledVector(dir(hip,k).applyQuaternion(inv),.67);l.targetC.copy(l.targetB).addScaledVector(dir(k,ank).applyQuaternion(inv),.70);l.observed=true}else l.observed=false
  }
 }
 handsInput(hands){
  for(const side of ["left","right"]){const f=this.fingers[side],h=hands?.[side];this.handsVisible[side]=!!(h?.world?.length===21&&this.arms[side].observed);
   if(this.handsVisible[side]){f.points=h.world.map(p=>V(p.x,-p.y,-p.z));f.last=performance.now()}else f.points=null}
 }
 update(dt,alpha){
  const v=k=>clamp(this.expr[k]||0),jaw=v("jawOpen"),pucker=Math.max(v("mouthPucker"),v("mouthFunnel")*.85),smL=v("mouthSmileLeft"),smR=v("mouthSmileRight"),frL=v("mouthFrownLeft"),frR=v("mouthFrownRight");
  this.chin.position.y=-.045-jaw*.12;this.chin.position.z=.047-jaw*.02;this.mouth.position.y=.030-jaw*.045;this.mouth.position.z=.435-jaw*.009;
  const width=clamp(.17+.05*(smL+smR)-.10*pucker+.025*(v("mouthStretchLeft")+v("mouthStretchRight")),.066,.27),height=.012+.102*clamp(jaw*.95+v("mouthFunnel")*.4-v("mouthClose")*.5)+.019*pucker;
  const corners=[.047*smR-.025*frR,.047*smL-.025*frL],upper=[],lower=[];
  for(let i=0;i<33;i++){const t=i/32,x=(t*2-1)*width,y=corners[0]*(1-t)+corners[1]*t,arch=Math.sin(Math.PI*t),z=.045-.024*Math.pow(Math.abs(2*t-1),1.6);upper.push(V(x,y+height*.56*arch,z));lower.push(V(x,y-height*arch,z))}
  updateTube(this.upperLip,upper,.014);updateTube(this.lowerLip,lower,.017);this.open.scale.set(width*.98,Math.max(.006,height*.76),.030);this.open.position.set(0,-height*.17,.022);
  this.teeth.visible=height>.025||smL+smR>.65;this.teeth.position.set(0,height*.22,.043);this.teeth.scale.set(width*.80,Math.min(.024,height*.31),.018);
  this.tongue.visible=height>.048;this.tongue.position.set(0,-height*.52,.043);this.tongue.scale.set(width*.50,Math.min(.024,height*.30),.016);
  this.cheeks[0].scale.x=.13+.028*v("cheekPuff");this.cheeks[1].scale.x=.13+.028*v("cheekPuff");
  this.eyes.forEach((e,i)=>{const s=i===0?"Right":"Left",blink=v("eyeBlink"+s),wide=v("eyeWide"+s),squint=v("eyeSquint"+s),open=clamp(1-blink*.96+wide*.28-squint*.3,.035,1.28);
   e.scl.scale.y=.094*open;e.pupil.scale.y=open;e.pupil.position.x=(v("eyeLookOut"+s)-v("eyeLookIn"+s))*e.sign*.045;e.pupil.position.y=(v("eyeLookUp"+s)-v("eyeLookDown"+s))*.035;e.upper.position.y=.087*open;e.lower.position.y=-.087*open;this.brows[i].position.y=.52+.09*v("browOuterUp"+s)+.065*v("browInnerUp")-.063*v("browDown"+s);this.brows[i].rotation.z=-e.sign*(.10+.23*v("browDown"+s)-.17*v("browInnerUp"))
  });
  this.body.rotation.set(this.bodyPitch,this.bodyTurn,this.bodyRoll,"YXZ");
  this.body.updateMatrixWorld(true);const inv=this.body.getWorldQuaternion(new T.Quaternion()).invert();
  let ix=0;for(const side of ["left","right"]){
   const a=this.arms[side],l=this.legs[side],f=this.fingers[side];const sign=f.sign;
   if(!a.observed){a.targetB.copy(a.a).add(V(sign*.24,-.52,0));a.targetC.copy(a.targetB).add(V(sign*.03,-.52,.07))}
   if(!l.observed){l.targetB.copy(l.a).add(V(sign*.035,-.67,0));l.targetC.copy(l.targetB).add(V(sign*.02,-.70,0))}
   for(const g of [a,l]){g.b.lerp(g.targetB,alpha);g.c.lerp(g.targetC,alpha);setPoint(g.j0,g.a);setPoint(g.j1,g.b);link(g.upper,g.a,g.b);link(g.fore,g.b,g.c);for(const [u,w] of [[g.a,g.b],[g.b,g.c]])link(this.debugLines[ix++],this.body.localToWorld(u.clone()),this.body.localToWorld(w.clone()))}
   a.j2.position.copy(a.c);link(a.sleeve,a.a.clone().lerp(a.b,.78),a.b);l.foot.position.copy(l.c).add(V(0,-.035,.10));
   f.palm.position.copy(a.c);const fore=a.c.clone().sub(a.b).normalize();let palmQ=new T.Quaternion().setFromUnitVectors(V(0,-1,0),fore);
   const hp=f.points;
   if(hp){const center=hp[9].clone().sub(hp[0]).applyQuaternion(inv).normalize(),across=hp[5].clone().sub(hp[17]).applyQuaternion(inv).normalize();const y=center.clone().negate(),x=across.clone().multiplyScalar(sign),z=x.clone().cross(y).normalize();x.copy(y.clone().cross(z).normalize());if(z.lengthSq()>.1)palmQ.setFromRotationMatrix(new T.Matrix4().makeBasis(x,y,z))}
   f.palm.quaternion.slerp(palmQ,alpha);
   const invHand=f.palm.quaternion.clone().invert();const lengths=[[.06,.048,.04],[.065,.047,.037],[.077,.053,.042],[.070,.048,.036],[.053,.040,.032]];
   const starts=[V(-sign*.087,-.045,0),V(-sign*.065,-.16,0),V(-sign*.018,-.19,0),V(sign*.030,-.18,0),V(sign*.075,-.145,0)];
   for(let j=0;j<5;j++){const chain=f.bones[j],ids=[1+j*4,2+j*4,3+j*4,4+j*4];let from=starts[j].clone();for(let k=0;k<3;k++){
     let d=V((j===0?-sign*.50:0),-1,k*.15).normalize();
     if(hp){d=hp[ids[k+1]].clone().sub(hp[ids[k]]).applyQuaternion(inv).applyQuaternion(invHand).normalize();if(d.lengthSq()<.1)d=V(0,-1,0)}
     const to=from.clone().addScaledVector(d,lengths[j][k]);f.local[j][k].lerp(from,alpha);f.local[j][k+1].lerp(to,alpha);link(chain[k].bone,f.local[j][k],f.local[j][k+1]);chain[k].joint.position.copy(f.local[j][k+1]);from=to
   }}
  }
  this.skeleton.visible=this.debug
 }
 render(){const y=this.full?1.82:2.55,d=(this.full?6.6:4.1)*this.zoom;this.target.set(0,y,0);this.camera.position.set(Math.sin(this.angle)*d,y+Math.sin(this.elevation)*d,Math.cos(this.angle)*d);this.camera.lookAt(this.target);this.renderer.render(this.scene,this.camera)}
}
