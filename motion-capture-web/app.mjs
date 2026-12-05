import {ARKIT,scores,headPose,normalize,relativePose,smooth,timeline,clamp} from "./core.mjs";
import {drawAvatar} from "./avatar.mjs";
const $=id=>document.getElementById(id);
const video=$("video"),mesh=$("mesh"),avatar=$("avatar"),ctx=mesh.getContext("2d");
let detector=null,init=null,mp=null,stream=null,mode="idle",token=0,raf=0,lastVideo=-1,lastDetect=0,lastSeen=0,lastMetric=0,started=0,raw={},pose={},neutral={},neutralPose={},filtered={},filteredPose={},edges=[],seen=0,frameTimes=[],ms=0,tracking=false,all=false,records=null,saved=null;
const keys=[["jawOpen","Ouverture de bouche"],["mouthSmileLeft","Sourire gauche"],["mouthSmileRight","Sourire droit"],["eyeBlinkLeft","Clignement gauche"],["eyeBlinkRight","Clignement droit"],["browInnerUp","Sourcils levés"],["mouthPucker","Lèvres arrondies"],["cheekPuff","Joues gonflées"]];
const label=(s,err=false)=>{$("status").textContent=s;$("status").classList.toggle("error",err);$("status").classList.toggle("live",tracking&&!err)};
function updateMeters(){const list=all?ARKIT.map(k=>[k,k]):keys;$("meters").replaceChildren(...list.map(([k,n])=>{const box=document.createElement("div");box.className="meter";box.dataset.key=k;const t=document.createElement("span");t.textContent=n;const num=document.createElement("b");num.textContent="0%";const bar=document.createElement("div"),i=document.createElement("i");bar.append(i);box.append(t,num,bar);return box}))}
function updateButtons(){const active=mode==="camera"||mode==="loading";$("start").disabled=active;$("stop").disabled=!active&&mode!=="demo";$("demo").disabled=active;$("calibrate").disabled=mode!=="camera"||!tracking;$("record").disabled=!tracking||mode!=="camera";$("download").disabled=!saved;}
function setTracking(b){tracking=b;$("camTag").textContent=mode==="demo"?"DÉMO":mode==="camera"?(b?"VISAGE DÉTECTÉ":"RECHERCHE DU VISAGE"):"CAMÉRA ARRÊTÉE";$("avatarTag").textContent=mode==="demo"?"DÉMO SIMULÉE":b?"SYNCHRONISÉ":"EN ATTENTE";$("camTag").classList.toggle("live",b&&mode==="camera");$("avatarTag").classList.toggle("live",b&&mode==="camera");updateButtons()}
export async function createTracker(runningMode="VIDEO"){
 const lib=await import("./vendor/vision_bundle.mjs");const files=await lib.FilesetResolver.forVisionTasks(new URL("./vendor/wasm",import.meta.url).href);
 const face=await lib.FaceLandmarker.createFromOptions(files,{baseOptions:{modelAssetPath:new URL("./models/face_landmarker.task",import.meta.url).href,delegate:"CPU"},runningMode,numFaces:1,minFaceDetectionConfidence:.5,minFacePresenceConfidence:.5,minTrackingConfidence:.5,outputFaceBlendshapes:true,outputFacialTransformationMatrixes:true});
 return {face,lib}
}
async function load(){if(detector)return;if(!init)init=createTracker().then(({face,lib})=>{detector=face;mp=lib;edges=lib.FaceLandmarker.FACE_LANDMARKS_TESSELATION||[]}).catch(e=>{init=null;throw e});await init}
function stopRecording(){if(records){if(records.length>=2){saved=timeline(records);$("notice").textContent="Courbes prêtes : "+saved.seconds+" s. Export local disponible."}records=null;$("record").textContent="● Enregistrer";$("record").classList.remove("recording");updateButtons()}}
function stop(){token++;cancelAnimationFrame(raf);raf=0;stopRecording();stream?.getTracks().forEach(t=>t.stop());stream=null;video.srcObject=null;mode="idle";raw={};pose={};neutral={};neutralPose={};filtered={};filteredPose={};frameTimes=[];lastVideo=-1;lastDetect=0;lastSeen=0;setTracking(false);$("placeholder").hidden=false;ctx.clearRect(0,0,mesh.width,mesh.height);$("points").textContent="—";$("coeffs").textContent="—";$("fps").textContent="—";$("ms").textContent="—";label("Prêt à démarrer");drawAvatar(avatar,{}, {},$("rigOverlay").checked)}
async function start(){
 stop();const current=++token;mode="loading";updateButtons();$("notice").textContent="";label("Autorisation de la caméra…");
 try{
  if(!navigator.mediaDevices?.getUserMedia)throw Error("Caméra indisponible : ouvrez cette page en HTTPS ou sur localhost.");
  const camera=await navigator.mediaDevices.getUserMedia({video:{width:{ideal:640},height:{ideal:480},facingMode:"user",frameRate:{ideal:30,max:30}},audio:false});
  if(current!==token){camera.getTracks().forEach(t=>t.stop());return}stream=camera;video.srcObject=camera;await video.play();if(current!==token)return;
  label("Chargement de Face Landmarker…");await load();if(current!==token)return;
  mode="camera";mesh.width=video.videoWidth||640;mesh.height=video.videoHeight||480;$("placeholder").hidden=true;started=performance.now();lastVideo=-1;lastDetect=0;lastMetric=0;setTracking(false);label("Placez votre visage face caméra");raf=requestAnimationFrame(loop);
 }catch(e){if(current!==token)return;stop();label(e.name==="NotAllowedError"?"Accès caméra refusé": "Impossible de démarrer",true);$("notice").textContent=e.name==="NotAllowedError"?"Autorisez la webcam dans votre navigateur, puis réessayez.":String(e.message||e)}
}
function drawCamera(p){
 const w=mesh.width,h=mesh.height;ctx.clearRect(0,0,w,h);ctx.save();if($("mirror").checked){ctx.translate(w,0);ctx.scale(-1,1)}ctx.drawImage(video,0,0,w,h);
 if(p&&$("showMesh").checked){
  ctx.strokeStyle="#60f4c968";ctx.lineWidth=.65;ctx.beginPath();for(const e of edges){const a=p[e.start],b=p[e.end];if(a&&b){ctx.moveTo(a.x*w,a.y*h);ctx.lineTo(b.x*w,b.y*h)}}ctx.stroke();
  ctx.fillStyle="#a5ffdf";ctx.beginPath();for(const q of p){ctx.moveTo(q.x*w+1.1,q.y*h);ctx.arc(q.x*w,q.y*h,1.1,0,Math.PI*2)}ctx.fill();
  for(const name of ["FACE_LANDMARKS_FACE_OVAL","FACE_LANDMARKS_LEFT_EYE","FACE_LANDMARKS_RIGHT_EYE","FACE_LANDMARKS_LIPS","FACE_LANDMARKS_LEFT_IRIS","FACE_LANDMARKS_RIGHT_IRIS"]){ctx.strokeStyle="#8ff5d7";ctx.lineWidth=1.6;ctx.beginPath();for(const e of mp.FaceLandmarker[name]||[]){const a=p[e.start],b=p[e.end];if(a&&b){ctx.moveTo(a.x*w,a.y*h);ctx.lineTo(b.x*w,b.y*h)}}ctx.stroke()}
 }
 ctx.restore();
}
function process(r,now){const p=r.faceLandmarks?.[0],coeff=r.faceBlendshapes?.[0]?.categories||[];if(p?.length){raw=scores(r);pose=headPose(p,mesh.width,mesh.height,$("mirror").checked);lastSeen=now;seen=p.length;if(!tracking){setTracking(true);label("Suivi facial actif")}drawCamera(p);$("points").textContent=p.length;$("coeffs").textContent=coeff.length;if(records){if(!records.length||now/1000-records.at(-1).t>=.024)records.push({t:now/1000,scores:{...raw},pose:{...pose}});if(records.length>=18000||records.at(-1).t-records[0].t>=600)stopRecording()}}else{drawCamera(null);if(tracking&&now-lastSeen>250){setTracking(false);label("Visage perdu · recentrez-vous");if(records)stopRecording();raw={};pose={};$("points").textContent="0";$("coeffs").textContent="0"}}}
function display(now){if(now-lastMetric<100)return;lastMetric=now;frameTimes=frameTimes.filter(x=>now-x<1500);$("fps").textContent=mode==="camera"?(frameTimes.length>1?((frameTimes.length-1)*1000/(frameTimes.at(-1)-frameTimes[0])).toFixed(1):"—"):"—";$("ms").textContent=mode==="camera"&&ms?ms.toFixed(1):"—";for(const n of $("meters").children){const x=Math.round(100*(raw[n.dataset.key]||0));n.querySelector("b").textContent=x+"%";n.querySelector("i").style.width=x+"%"}if(records?.length){const t=Math.floor(records.at(-1).t-records[0].t);$("recordTime").textContent=String(Math.floor(t/60)).padStart(2,"0")+":"+String(t%60).padStart(2,"0")}}
let previous=0;
function loop(now){if(mode!=="camera"&&mode!=="demo")return;const dt=previous?clamp((now-previous)/1000,.005,.12):1/24;previous=now;
 if(mode==="camera"&&!document.hidden&&video.readyState>=2&&video.currentTime!==lastVideo&&now-lastDetect>=1000/Number($("rate").value)-2){lastVideo=video.currentTime;lastDetect=now;try{const t=performance.now(),r=detector.detectForVideo(video,now);ms=ms?ms*.82+(performance.now()-t)*.18:performance.now()-t;frameTimes.push(now);process(r,now)}catch(e){stop();label("Erreur de suivi facial",true);$("notice").textContent=String(e.message||e);return}}
 if(mode==="demo"){const t=(now-started)/1000;raw={jawOpen:Math.max(0,Math.sin(t*3))*.75,mouthSmileLeft:.45+.4*Math.sin(t*1.4),mouthSmileRight:.45+.4*Math.sin(t*1.4),browInnerUp:Math.max(0,Math.sin(t*1.8))*.7,eyeBlinkLeft:Math.pow(Math.max(0,Math.cos(t*2.7)),35),eyeBlinkRight:Math.pow(Math.max(0,Math.cos(t*2.7)),35),mouthPucker:Math.max(0,Math.sin(t*1.9+1))*.6};pose={yaw:.55*Math.sin(t*.8),pitch:.22*Math.sin(t*1.2),roll:.12*Math.sin(t*.75),tx:0,ty:0}}
 const f=Number($("smooth").value)/100;filtered=smooth(filtered,normalize(raw,neutral),f,dt);filteredPose=smooth(filteredPose,relativePose(pose,neutralPose),f,dt);
 // Camera mirror reverses anatomical side on screen: default mirror gives user's left on screen-left.
 let mapped=filtered;if(!$("mirror").checked){mapped={...filtered};for(const k of ARKIT)if(k.endsWith("Left")){const r=k.slice(0,-4)+"Right";if(r in filtered){mapped[k]=filtered[r];mapped[r]=filtered[k]}}}
 drawAvatar(avatar,mapped,filteredPose,$("rigOverlay").checked);display(now);raf=requestAnimationFrame(loop)
}
$("start").onclick=start;$("stop").onclick=stop;$("demo").onclick=()=>{stop();mode="demo";started=performance.now();$("notice").textContent="Démonstration simulée, sans caméra ni inférence réelle.";setTracking(false);label("Démonstration · expressions simulées");raf=requestAnimationFrame(loop)};
$("calibrate").onclick=()=>{if(mode==="camera"&&tracking){neutral={...raw};neutralPose={...pose};filtered={};filteredPose={};$("notice").textContent="Pose neutre enregistrée. Bougez la tête, souriez, clignez des yeux."}};
$("mirror").onchange=()=>{neutralPose={};filteredPose={}};$("smooth").oninput=()=>$("smoothValue").textContent=$("smooth").value+"%";
$("allScores").onclick=()=>{all=!all;$("allScores").textContent=all?"Vue essentielle":"Tous les coefficients";updateMeters()};
$("record").onclick=()=>{if(records){stopRecording();return}if(mode!=="camera"||!tracking)return;records=[];$("record").textContent="■ Terminer";$("record").classList.add("recording");$("recordTime").textContent="00:00";$("notice").textContent="Enregistrement des coefficients uniquement (10 min maximum)."};
$("download").onclick=()=>{if(!saved)return;const u=URL.createObjectURL(new Blob([JSON.stringify(saved,null,2)],{type:"application/json"})),a=document.createElement("a");a.href=u;a.download="FacialForge_capture.json";a.click();setTimeout(()=>URL.revokeObjectURL(u),5000)};
window.addEventListener("pagehide",stop);document.addEventListener("visibilitychange",()=>{if(document.hidden&&records)stopRecording()});updateMeters();stop();
