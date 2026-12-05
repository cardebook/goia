import * as T from "../vendor/three.module.mjs";
import {clamp} from "./math.mjs";
const V=(x=0,y=0,z=0)=>new T.Vector3(x,y,z),Q=()=>new T.Quaternion();
const copy=p=>p.map(q=>({x:q.x,y:q.y,z:q.z}));
function bounds(p){return {l:Math.min(...p.map(q=>q.x)),r:Math.max(...p.map(q=>q.x)),t:Math.min(...p.map(q=>q.y)),b:Math.max(...p.map(q=>q.y))}}
function frame(p,w,h){
 if(!p||p.length<468)return null;
 const v=i=>V(p[i].x*w,-p[i].y*h,-p[i].z*w);
 const a=v(33),b=v(263),o=a.clone().add(b).multiplyScalar(.5),x=b.clone().sub(a),s=x.length();
 if(s<15)return null;x.normalize();
 const y=v(10).sub(o);y.addScaledVector(x,-y.dot(x)).normalize();const z=x.clone().cross(y).normalize();if(z.lengthSq()<.5)return null;
 const q=Q().setFromRotationMatrix(new T.Matrix4().makeBasis(x,y,z)),inv=q.clone().invert();
 return {o,s,q,local:p.map((p,i)=>v(i).sub(o).applyQuaternion(inv).divideScalar(s))}
}
function fade(x,a,b){const t=clamp((x-a)/(b-a));return t*t*(3-2*t)}
function faceDetail(p,pts,w,h){
 const dist=(i,j)=>Math.hypot((pts[i].x-pts[j].x)*w,(pts[i].y-pts[j].y)*h);
 const region=(i,j,rx,ry)=>{const a=pts[i],b=pts[j],x=(p.x-(a.x+b.x)/2)*w,y=(p.y-(a.y+b.y)/2)*h;return 1-fade(Math.hypot(x/rx,y/ry),.75,1.3)};
 const eye=Math.max(15,dist(33,263)),mouth=Math.max(10,dist(61,291));
 return Math.max(region(33,133,eye*.27,eye*.16),region(362,263,eye*.27,eye*.16),region(61,291,mouth*.67,mouth*.45))
}
function textureWithMask(snapshot,mask){
 const c=document.createElement("canvas");c.width=snapshot.width;c.height=snapshot.height;const x=c.getContext("2d");x.drawImage(snapshot,0,0);
 const m=document.createElement("canvas");m.width=mask.width;m.height=mask.height;const ctx=m.getContext("2d"),im=ctx.createImageData(m.width,m.height);
 for(let i=0;i<mask.data.length;i++){im.data[i*4]=im.data[i*4+1]=im.data[i*4+2]=255;im.data[i*4+3]=Math.round(255*fade(mask.data[i],.40,.76))}
 ctx.putImageData(im,0,0);x.globalCompositeOperation="destination-in";x.imageSmoothingEnabled=true;x.drawImage(m,0,0,c.width,c.height);x.globalCompositeOperation="source-over";return c;
}
export class PersonalBust{
 constructor(snapshot,landmarks,mask,video){
  this.w=snapshot.width;this.h=snapshot.height;this.ref=copy(landmarks);this.refFrame=frame(this.ref,this.w,this.h);
  if(!this.refFrame||this.ref.length!==478)throw Error("Les 478 repères du visage sont nécessaires.");
  const w=this.w,h=this.h,box=bounds(this.ref.slice(0,468)),fw=box.r-box.l,fh=box.b-box.t,cx=(box.l+box.r)/2,cy=(box.t+box.b)/2;
  if(fw<.12||fh<.15||box.l<.015||box.r>.985||box.t<.015||box.b>.98)throw Error("Cadrez votre visage entier, un peu plus près, puis réessayez.");
  const eye=(this.ref[33].x+this.ref[263].x)/2,span=Math.abs(this.ref[263].x-this.ref[33].x);
  if(Math.abs(this.ref[1].x-eye)>span*.25)throw Error("Placez-vous de face pour créer la référence.");
  if(!mask?.data||mask.data.length!==mask.width*mask.height)throw Error("Détourage du buste indisponible.");
  const mi=Math.min(mask.height-1,Math.max(0,Math.floor(cy*mask.height)))*mask.width+Math.min(mask.width-1,Math.max(0,Math.floor(cx*mask.width)));
  if(mask.data[mi]<.5)throw Error("Le buste n'a pas été correctement détouré. Améliorez la lumière.");
  this.crop={l:Math.max(0,cx-fw*1.52),r:Math.min(1,cx+fw*1.52),t:Math.max(0,box.t-fh*.52),b:Math.min(1,box.b+fh*1.12)};
  this.center=V(cx*w,-(box.t+box.b)/2*h,0);this.unit=this.refFrame.s;this.box=box;this.refDepth=this.ref[168].z*w;
  this.scene=new T.Scene();this.scene.background=new T.Color(0x282b3c);this.camera=new T.OrthographicCamera(-1,1,1,-1,.01,100);
  const pts=this.ref.map(q=>[q.x*w,q.y*h]),ids=this.ref.map((_,i)=>i),crop=this.crop;
  // Include hair, neck, shoulders and clothing with a surrounding grid, excluding the dense facial area.
  const nx=26,ny=28;
  for(let j=0;j<=ny;j++)for(let i=0;i<=nx;i++){
   const x=crop.l+(crop.r-crop.l)*i/nx,y=crop.t+(crop.b-crop.t)*j/ny;
   const ex=(x-cx)/(fw*.53),ey=(y-cy)/(fh*.54);
   if(ex*ex+ey*ey<1.09)continue;pts.push([x*w,y*h]);ids.push(-1)
  }
  if(!globalThis.Delaunator?.from)throw Error("Triangulateur indisponible.");
  const tris=globalThis.Delaunator.from(pts).triangles;
  const pos=new Float32Array(pts.length*3),uv=new Float32Array(pts.length*2),detail=new Float32Array(pts.length),weight=new Float32Array(pts.length);
  for(let i=0;i<pts.length;i++){
   const [x,y]=pts[i],q=this.ref[ids[i]],xx=x/w,yy=y/h;
   const ex=(xx-cx)/(fw*.64),ey=(yy-cy)/(fh*.80),edge=Math.hypot(ex,ey);
   const isHead=q?1:1-fade(yy,box.b+fh*.08,box.b+fh*.65);
   const horizontal=1-fade(Math.abs(ex),.91,1.53);
   weight[i]=q?1:isHead*horizontal;
   // Inferred visible facial relief, not a reconstruction of hidden head surfaces.
   const z=q?(-q.z*w+this.refDepth)*.80:-Math.min(.48,Math.max(0,edge-.58)*.25)*this.unit*weight[i];
   pos[i*3]=(x-this.center.x)/this.unit;pos[i*3+1]=(-y-this.center.y)/this.unit;pos[i*3+2]=z/this.unit;
   uv[i*2]=xx;uv[i*2+1]=1-yy;
   detail[i]=q?faceDetail(q,this.ref,w,h):0;
  }
  this.ids=ids;this.weights=weight;this.base=pos.slice();this.display=pos.slice();
  this.geo=new T.BufferGeometry();this.geo.setAttribute("position",new T.BufferAttribute(this.display,3).setUsage(T.DynamicDrawUsage));this.geo.setAttribute("uv",new T.BufferAttribute(uv,2));this.geo.setAttribute("liveUv",new T.BufferAttribute(uv.slice(),2).setUsage(T.DynamicDrawUsage));this.geo.setAttribute("detail",new T.BufferAttribute(detail,1));this.geo.setIndex(new T.BufferAttribute(Uint32Array.from(tris),1));
  this.referenceCanvas=textureWithMask(snapshot,mask);this.refTex=new T.CanvasTexture(this.referenceCanvas);this.refTex.colorSpace=T.NoColorSpace;this.refTex.minFilter=T.LinearFilter;
  this.videoTex=new T.VideoTexture(video);this.videoTex.colorSpace=T.NoColorSpace;this.videoTex.minFilter=T.LinearFilter;
  this.mat=new T.ShaderMaterial({side:T.DoubleSide,transparent:true,depthWrite:true,toneMapped:false,uniforms:{refTex:{value:this.refTex},liveTex:{value:this.videoTex},live:{value:0}},vertexShader:"attribute vec2 liveUv; attribute float detail; varying vec2 vUv0; varying vec2 vLive; varying float vDetail; void main(){vUv0=uv;vLive=liveUv;vDetail=detail;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0);}",fragmentShader:"uniform sampler2D refTex; uniform sampler2D liveTex; uniform float live; varying vec2 vUv0; varying vec2 vLive; varying float vDetail; void main(){vec4 c=texture2D(refTex,vUv0);if(c.a<0.035)discard;vec3 d=texture2D(liveTex,clamp(vLive,0.0,1.0)).rgb;gl_FragColor=vec4(mix(c.rgb,d,clamp(vDetail*live,0.0,1.0)),c.a);}"});
  this.mesh=new T.Mesh(this.geo,this.mat);this.mesh.frustumCulled=false;this.scene.add(this.mesh);this.poseQ=Q();this.shift=V();this.refShoulder=null;this.last=null;this.report={landmarks:478,vertices:pts.length,triangles:tris.length/3,texture:[w,h],type:"single-view textured bust relief"};
 }
 update(points,pose,dt,details=true){
  if(!points||points.length!==478){this.mat.uniforms.live.value=0;return;}
  const f=frame(points,this.w,this.h);if(!f)return;
  // Decompose head rotation and local facial expression, retaining reference proportions.
  const q=f.q.clone().multiply(this.refFrame.q.clone().invert()),e=new T.Euler().setFromQuaternion(q,"YXZ");
  const yaw=clamp(e.y,-.52,.52),pitch=clamp(e.x,-.34,.34),roll=clamp(e.z,-.30,.30),desired=Q().setFromEuler(new T.Euler(pitch,yaw,roll,"YXZ"));
  const gain=1-Math.exp(-Math.max(.01,dt)/.075);
  if(this.poseQ.angleTo(desired)>.012)this.poseQ.slerp(desired,gain);
  if(pose?.[11]&&pose?.[12]&&(pose[11].visibility??1)>.55&&(pose[12].visibility??1)>.55){
   const shoulder=V((pose[11].x+pose[12].x)/2,(pose[11].y+pose[12].y)/2,0);
   if(!this.refShoulder)this.refShoulder=shoulder.clone();
   const target=shoulder.sub(this.refShoulder);target.set(clamp(target.x*this.w/this.unit,-.23,.23),clamp(-target.y*this.h/this.unit,-.18,.18),0);
   if(target.distanceTo(this.shift)>.016)this.shift.lerp(target,gain*.45)
  }
  const pos=this.geo.attributes.position,uv=this.geo.attributes.liveUv,rot=this.poseQ,scale=1.0,base=this.base,refF=this.refFrame;
  const liveUv=uv.array;
  for(let i=0;i<this.ids.length;i++){
   const id=this.ids[i],a=V(base[i*3],base[i*3+1],base[i*3+2]),wt=this.weights[i];
   if(id>=0){const d=f.local[id].clone().sub(refF.local[id]);d.set(clamp(d.x,-.22,.22),clamp(d.y,-.26,.26),clamp(d.z,-.18,.18));if(d.length()<.006)d.set(0,0,0);
    d.applyQuaternion(refF.q);a.addScaledVector(d,scale);
    liveUv[i*2]=points[id].x;liveUv[i*2+1]=1-points[id].y
   }
   const b=a.clone().applyQuaternion(rot);a.lerp(b,wt);a.addScaledVector(this.shift,1-wt*.40);
   const off=i*3;for(const [j,key] of [[0,"x"],[1,"y"],[2,"z"]]){const v=a[key]-this.display[off+j];if(Math.abs(v)>.003)this.display[off+j]+=v*(id>=0?Math.max(.55,gain):gain)}
  }
  pos.needsUpdate=true;uv.needsUpdate=true;this.mat.uniforms.live.value=details?1-fade(Math.abs(yaw),.34,.52):0
 }
 reset(){this.poseQ.identity();this.shift.set(0,0,0);this.refShoulder=null;this.display.set(this.base);this.geo.attributes.position.needsUpdate=true;this.mat.uniforms.live.value=0;}
 render(renderer,aspect,view,angle,elevation,zoom){
  const c=this.crop,b=this.box,w=this.w,h=this.h,u=this.unit;
  const face=view==="face",l=face?b.l-(b.r-b.l)*.22:c.l,r=face?b.r+(b.r-b.l)*.22:c.r,t=face?Math.max(c.t,b.t-(b.b-b.t)*.28):c.t,bot=face?Math.min(c.b,b.b+(b.b-b.t)*.13):c.b;
  const x=((l+r)*w/2-this.center.x)/u,y=(-(t+bot)*h/2-this.center.y)/u;
  const hh=Math.max((bot-t)*h/u/2,(r-l)*w/u/(2*Math.max(.2,aspect)))*1.10*clamp(zoom,.85,1.8);
  this.camera.left=-hh*aspect;this.camera.right=hh*aspect;this.camera.top=hh;this.camera.bottom=-hh;this.camera.updateProjectionMatrix();
  const a=clamp(angle,-.48,.48),el=clamp(elevation,-.20,.20),d=12;
  this.camera.position.set(x+Math.sin(a)*d,y+Math.sin(el)*d,Math.cos(a)*d);this.camera.lookAt(x,y,0);
  renderer.render(this.scene,this.camera)
 }
 dispose(){this.geo.dispose();this.mat.dispose();this.refTex.dispose();this.videoTex.dispose();this.referenceCanvas.width=1;this.referenceCanvas.height=1;this.ref=[];this.ids=[];this.refFrame=null;this.scene.clear()}
}
export async function makePersonalBust(snapshot,video,lib,files){
 let face,pose;
 try{
  face=await lib.FaceLandmarker.createFromOptions(files,{baseOptions:{modelAssetPath:new URL("../models/face_landmarker.task",import.meta.url).href,delegate:"CPU"},runningMode:"IMAGE",numFaces:1,outputFaceBlendshapes:true});
  const result=face.detect(snapshot),p=result.faceLandmarks?.[0];if(!p||p.length!==478)throw Error("Aucun visage entier détecté dans la référence.");
  const jaw=result.faceBlendshapes?.[0]?.categories?.find(x=>x.categoryName==="jawOpen")?.score||0;if(jaw>.38)throw Error("Fermez légèrement la bouche, puis recréez la référence.");
  const landmarks=copy(p);face.close();face=null;
  pose=await lib.PoseLandmarker.createFromOptions(files,{baseOptions:{modelAssetPath:new URL("../models/pose_landmarker_full.task",import.meta.url).href,delegate:"CPU"},runningMode:"IMAGE",numPoses:1,outputSegmentationMasks:true});
  const pr=pose.detect(snapshot),m=pr.segmentationMasks?.[0];if(!m)throw Error("Buste non détecté. Reculez légèrement.");
  let mask;try{mask={width:m.width,height:m.height,data:Float32Array.from(m.getAsFloat32Array())}}finally{for(const a of pr.segmentationMasks||[])a.close()}
  return new PersonalBust(snapshot,landmarks,mask,video)
 }finally{face?.close();pose?.close()}
}
