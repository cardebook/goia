// Real skinned template personalization. No video texture, no captured frames used for playback.
// The 3D geometry is fitted to observations; unseen hair, skull, ears, teeth and body remain Rocketbox.
import * as T from "../vendor/three.module.mjs";
import {clamp} from "./math.mjs";
const V=(x=0,y=0,z=0)=>new T.Vector3(x,y,z),Q=()=>new T.Quaternion(),mix=(a,b,t)=>a+(b-a)*t;
const smooth=(a,b,v)=>{const t=clamp((v-a)/(b-a));return t*t*(3-2*t)};
const oval=[10,338,297,332,284,251,389,356,454,323,361,288,397,365,379,378,400,377,152,148,176,149,150,136,172,58,132,93,234,127,162,21,54,103,67,109];
const lip=[61,146,91,181,84,17,314,405,321,375,291,409,270,269,267,0,37,39,40,185];
function headFrame(points,w,h){
 if(!points||points.length<468)throw Error("Visage incomplet.");
 const v=i=>V(points[i].x*w,-points[i].y*h,-points[i].z*w);
 const a=v(33),b=v(263),o=a.clone().add(b).multiplyScalar(.5),x=b.clone().sub(a),span=x.length();
 if(span<15)throw Error("Rapprochez votre visage.");
 x.normalize();const y=v(10).sub(o);y.addScaledVector(x,-y.dot(x)).normalize();const z=x.clone().cross(y).normalize();
 if(z.lengthSq()<.5)throw Error("Orientation du visage indéterminée.");
 const q=Q().setFromRotationMatrix(new T.Matrix4().makeBasis(x,y,z)),inverse=q.clone().invert();
 return {o,span,q,local:Array.from({length:468},(_,i)=>v(i).sub(o).applyQuaternion(inverse).divideScalar(span))};
}
function distanceToSegment(x,y,a,b){const dx=b.x-a.x,dy=b.y-a.y,t=clamp(((x-a.x)*dx+(y-a.y)*dy)/Math.max(1e-10,dx*dx+dy*dy));return Math.hypot(x-a.x-t*dx,y-a.y-t*dy)}
function signedDistance(x,y,polygon){let inside=false,d=Infinity;for(let i=0,j=polygon.length-1;i<polygon.length;j=i++){const a=polygon[i],b=polygon[j];if((a.y>y)!==(b.y>y)&&x<(b.x-a.x)*(y-a.y)/(b.y-a.y)+a.x)inside=!inside;d=Math.min(d,distanceToSegment(x,y,a,b))}return inside?d:-d}
function closest(p,pts,k=5){let best=[];for(let i=0;i<468;i++){const d=(p.x-pts[i].x)**2+(p.y-pts[i].y)**2;const row={i,d};if(best.length<k){best.push(row);best.sort((a,b)=>a.d-b.d)}else if(d<best.at(-1).d){best[best.length-1]=row;best.sort((a,b)=>a.d-b.d)}}return best}
function interpolate(best,fn){let sum=0,out=V();for(const {i,d} of best){const w=1/(d+0.000025);out.addScaledVector(fn(i),w);sum+=w}return out.divideScalar(sum||1)}
async function detector(lib,files){return lib.FaceLandmarker.createFromOptions(files,{baseOptions:{modelAssetPath:new URL("../models/face_landmarker.task",import.meta.url).href,delegate:"CPU"},runningMode:"IMAGE",numFaces:1,minFaceDetectionConfidence:.35,minFacePresenceConfidence:.35,outputFaceBlendshapes:true})}
function readFace(det,canvas,front=false){const r=det.detect(canvas),p=r.faceLandmarks?.[0];if(p?.length!==478)throw Error("Aucun visage entier détecté.");const f=headFrame(p,canvas.width,canvas.height),e=new T.Euler().setFromQuaternion(f.q,"YXZ"),jaw=r.faceBlendshapes?.[0]?.categories?.find(x=>x.categoryName==="jawOpen")?.score||0;if(jaw>.38)throw Error("Gardez la bouche au repos pendant la référence.");if(front&&Math.abs(e.y)>.33)throw Error("Placez-vous de face pour la première référence.");return {points:p.map(q=>({x:q.x,y:q.y,z:q.z})),frame:f,yaw:e.y,scores:Object.fromEntries((r.faceBlendshapes?.[0]?.categories||[]).map(x=>[x.categoryName,x.score]))}}
async function renderTemplate(rig,det){
 const source=rig.morphs.find(m=>m.material?.name==="m006_head");
 if(!source?.geometry?.attributes?.position)throw Error("Maillage facial Rocketbox absent.");
 const box=new T.Box3().setFromBufferAttribute(source.geometry.attributes.position),center=box.getCenter(V()),size=box.getSize(V()),half=Math.max(size.y*.63,size.x*.74),W=768;
 const canvas=document.createElement("canvas");canvas.width=W;canvas.height=W;
 const renderer=new T.WebGLRenderer({canvas,antialias:true,preserveDrawingBuffer:true});renderer.setSize(W,W,false);renderer.outputColorSpace=T.SRGBColorSpace;renderer.setClearColor(0x9ca5b5);
 const scene=new T.Scene();scene.add(new T.HemisphereLight(0xffffff,0xdddddd,2.4));const light=new T.DirectionalLight(0xffffff,2.6);light.position.set(center.x+.5,center.y+1,2);scene.add(light);
 const mat=source.material.clone();mat.side=T.DoubleSide;
 const mesh=new T.Mesh(source.geometry,mat);scene.add(mesh);
 const hair=rig.morphs.find(m=>m.material?.name==="m006_opacity");let hairMat;if(hair){hairMat=hair.material.clone();scene.add(new T.Mesh(hair.geometry,hairMat))}
 const cam=new T.OrthographicCamera(-half,half,half,-half,.01,10);
 let face=null,side=1;
 try{
  for(const z of [1,-1]){cam.position.set(center.x,center.y,center.z+z*2);cam.lookAt(center);renderer.render(scene,cam);try{const f=readFace(det,canvas,true);face=f;side=z;break}catch{}}
  if(!face)throw Error("Le modèle 3D de référence n’a pas pu être calibré par le détecteur facial.");
  const proj=p=>{const q=p.clone().project(cam);return {x:(q.x+1)/2,y:(1-q.y)/2}};
  const raycaster=new T.Raycaster(),anchors=[];mesh.updateMatrixWorld(true);cam.updateMatrixWorld(true);
  for(let i=0;i<468;i++){const p=face.points[i];raycaster.setFromCamera(new T.Vector2(p.x*2-1,1-p.y*2),cam);const hits=raycaster.intersectObject(mesh,false);anchors.push(hits.length?hits[0].point.clone():null)}
  const span=face.frame.span/W*half*2;
  const report={source,originalGeometry:source.geometry,originalMaterial:source.material,face,anchors,span,half,center,side,projected:Array.from({length:source.geometry.attributes.position.count},(_,i)=>proj(V().fromBufferAttribute(source.geometry.attributes.position,i))),box};
  return report;
 }finally{mat.dispose();hairMat?.dispose();renderer.dispose();renderer.forceContextLoss();canvas.width=1;canvas.height=1}
}
function photoCanvas(canvas){const copy=document.createElement("canvas");copy.width=canvas.width;copy.height=canvas.height;copy.getContext("2d").drawImage(canvas,0,0);return copy}
function cloneReference(snapshot,det,front){const f=readFace(det,snapshot,front);const p=f.points,box=oval.map(i=>p[i]);const xs=box.map(p=>p.x),ys=box.map(p=>p.y);if(Math.max(...xs)-Math.min(...xs)<.14||Math.min(...xs)<.01||Math.max(...xs)>.99||Math.min(...ys)<.01||Math.max(...ys)>.99)throw Error("Cadrez le visage entier plus près de la caméra.");return {...f,canvas:front?photoCanvas(snapshot):null,w:snapshot.width,h:snapshot.height}}
function averagedLocal(ref,profiles,i){
 const a=ref.frame.local[i].clone();if(!profiles.length)return a;
 const side=profiles.map(r=>r.frame.local[i]);const b=side.reduce((v,p)=>v.add(p),V()).divideScalar(side.length);
 // Frontal width/height remain stable; angled observations refine inferred depth.
 return V(mix(a.x,b.x,.20),mix(a.y,b.y,.20),mix(a.z,b.z,.52))
}
function textureWeight(p,points){
 const poly=oval.map(i=>points[i]),d=signedDistance(p.x,p.y,poly);
 // Keep real model eyeballs/inner mouth; blend reference around the features.
 const spot=(indices,rx,ry)=>{const center=indices.reduce((v,i)=>({x:v.x+points[i].x/indices.length,y:v.y+points[i].y/indices.length}),{x:0,y:0});return smooth(.42,1.12,Math.hypot((p.x-center.x)/rx,(p.y-center.y)/ry))};
 const span=Math.hypot(points[33].x-points[263].x,points[33].y-points[263].y),w=Math.max(.035,Math.abs(points[61].x-points[291].x));
 const eyes=spot([33,133,159,145],span*.20,span*.105)*spot([362,263,386,374],span*.20,span*.105);
 const mouth=spot([13,14],w*.45,w*.095);
 return smooth(-.010,.018,d)*mix(.12,1,eyes)*mix(.10,1,mouth);
}
export class FittedIdentity{
 constructor(rig,template,reference){this.rig=rig;this.template=template;this.reference=reference;this.profiles=[];this.source=template.source;this.originalGeometry=template.originalGeometry;this.originalMaterial=template.originalMaterial;this.active=false;this.geometry=null;this.material=null;this.texture=null;this.report=null;this.rebuild()}
 addProfile(ref){const yaw=ref.yaw-this.reference.yaw;if(Math.abs(yaw)<.16||Math.abs(yaw)>.86)throw Error("Tournez la tête d’environ 20 à 40 degrés, puis reprenez une référence.");const side=Math.sign(yaw);if(this.profiles.some(p=>Math.sign(p.yaw-this.reference.yaw)===side))throw Error("Cet angle existe déjà. Tournez la tête de l’autre côté.");this.profiles.push(ref);try{this.rebuild()}catch(e){this.profiles.pop();throw e}return this.report}
 rebuild(){
  const t=this.template,r=this.reference,g=this.originalGeometry.clone(),pos=g.attributes.position,uv=new Float32Array(pos.count*2),weight=new Float32Array(pos.count);
  const target=t.face.frame,source=r.frame,scale=t.span,points=t.face.points,refPoints=r.points,base=this.originalGeometry.attributes.position;
  const dx=t.side===1?1:-1;const zrange=t.box.max.z-t.box.min.z;const shape=[],uvdelta=[];
  for(let i=0;i<468;i++){
   const a=averagedLocal(r,this.profiles,i),b=target.local[i],d=a.clone().sub(b);
   // Limit retopology displacement to preserve the established skin and 52 expression deltas.
   d.set(clamp(d.x,-.28,.28),clamp(d.y,-.32,.32),clamp(d.z,-.24,.24)*.70).multiplyScalar(scale).applyQuaternion(target.q);d.x*=dx;d.z*=dx;shape.push(d);
   // Translate template-local 2D coordinates to the real portrait, using the reference landmarks.
   const q=refPoints[i],p=points[i],x=p.x,y=p.y;uvdelta.push(V(q.x-x,q.y-y,0));
  }
  let moved=0,painted=0,maxMove=0;
  for(let i=0;i<pos.count;i++){
   const p=t.projected[i],v=V().fromBufferAttribute(base,i),neighbors=closest(p,points,5),poly=oval.map(j=>points[j]);
   const sd=signedDistance(p.x,p.y,poly),front=t.side*(v.z-t.center.z),f=smooth(-zrange*.11,zrange*.22,front),geomWeight=smooth(-.035,.035,sd)*f;
   const d=interpolate(neighbors,j=>shape[j]).multiplyScalar(geomWeight);
   if(d.length()>.0002){moved++;maxMove=Math.max(maxMove,d.length())}v.add(d);pos.setXYZ(i,v.x,v.y,v.z);
   // The UV mapping is fixed in the mesh, so lips and cheeks deform with native morphs.
   const m=interpolate(neighbors,j=>uvdelta[j]);uv[i*2]=clamp(p.x+m.x);uv[i*2+1]=1-clamp(p.y+m.y);
   weight[i]=textureWeight(p,points)*f;if(weight[i]>.25)painted++;
  }
  if(moved<100||painted<80||!Number.isFinite(maxMove)){g.dispose();throw Error("Ajustement 3D insuffisant, réessayez avec une référence mieux éclairée.")}
  pos.needsUpdate=true;g.setAttribute("identityUv",new T.BufferAttribute(uv,2));g.setAttribute("identityWeight",new T.BufferAttribute(weight,1));g.computeVertexNormals();g.computeBoundingBox();g.computeBoundingSphere();
  const tex=new T.CanvasTexture(r.canvas);tex.colorSpace=T.SRGBColorSpace;tex.minFilter=T.LinearFilter;tex.magFilter=T.LinearFilter;
  const mat=this.originalMaterial.clone();mat.onBeforeCompile=shader=>{
   shader.uniforms.identityMap={value:tex};
   shader.vertexShader=shader.vertexShader.replace("#include <common>","#include <common>\nattribute vec2 identityUv; attribute float identityWeight; varying vec2 vIdentityUv; varying float vIdentityWeight;").replace("#include <uv_vertex>","#include <uv_vertex>\nvIdentityUv=identityUv;vIdentityWeight=identityWeight;");
   shader.fragmentShader=shader.fragmentShader.replace("#include <common>","#include <common>\nuniform sampler2D identityMap; varying vec2 vIdentityUv; varying float vIdentityWeight;").replace("#include <map_fragment>","#include <map_fragment>\nvec3 identityColor=texture2D(identityMap,vIdentityUv).rgb; diffuseColor.rgb=mix(diffuseColor.rgb,identityColor,clamp(vIdentityWeight,0.0,1.0));");
  };mat.customProgramCacheKey=()=>"abl-fitted-identity-v7";
  const oldG=this.geometry,oldM=this.material,oldT=this.texture;
  this.geometry=g;this.material=mat;this.texture=tex;
  if(this.active){this.source.geometry=g;this.source.material=mat}
  oldG?.dispose();oldM?.dispose();oldT?.dispose();
  this.report={type:"fitted skinned 3D head",vertices:pos.count,changedVertices:moved,texturedVertices:painted,maxDisplacement:maxMove,referenceViews:1+this.profiles.length,expressionNames:Object.keys(this.source.morphTargetDictionary||{}).filter(n=>!n.startsWith("viseme_")).length,texture:[r.w,r.h],videoTexture:false,originalSkinPreserved:true};
 }
 setActive(active){this.active=active;this.source.geometry=active?this.geometry:this.originalGeometry;this.source.material=active?this.material:this.originalMaterial;this.rig.identityActive=active}
 reset(){} // The normal native rig handles motion reset.
 dispose(){this.setActive(false);this.geometry?.dispose();this.material?.dispose();this.texture?.dispose();this.reference.canvas.width=1;this.reference.canvas.height=1;this.profiles=[]}
}
export async function makeFittedIdentity(rig,snapshot,lib,files){
 let det;try{det=await detector(lib,files);const reference=cloneReference(snapshot,det,true),template=rig.identityTemplate||(rig.identityTemplate=await renderTemplate(rig,det));return new FittedIdentity(rig,template,reference)}finally{det?.close()}
}
export async function addFittedAngle(identity,snapshot,lib,files){let det;try{det=await detector(lib,files);const ref=cloneReference(snapshot,det,false);return identity.addProfile(ref)}finally{det?.close()}}
