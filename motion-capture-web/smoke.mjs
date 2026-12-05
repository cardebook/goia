import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import assert from "node:assert/strict";
import puppeteer from "puppeteer-core";
const root=path.resolve(process.argv[2]),fixture=fs.readFileSync(process.argv[3]).toString("base64");
const mime={".html":"text/html",".mjs":"application/javascript",".js":"application/javascript",".css":"text/css",".wasm":"application/wasm",".json":"application/json",".task":"application/octet-stream"};
const server=http.createServer((req,res)=>{const p=path.resolve(root,"."+new URL(req.url,"http://localhost").pathname);if(p!==root&&!p.startsWith(root+path.sep)){res.writeHead(403).end();return}let f=p;try{if(fs.statSync(f).isDirectory())f=path.join(f,"index.html");res.setHeader("Content-Type",mime[path.extname(f)]||"application/octet-stream");fs.createReadStream(f).pipe(res)}catch{res.writeHead(404).end()}});
let browser;
try{
 await new Promise(r=>server.listen(0,"127.0.0.1",r));
 browser=await puppeteer.launch({executablePath:process.env.CHROME_BIN||"/usr/bin/google-chrome",headless:true,args:["--no-sandbox","--disable-dev-shm-usage","--disable-gpu","--autoplay-policy=no-user-gesture-required"],protocolTimeout:120000});
 const page=await browser.newPage();page.on("pageerror",e=>console.log("PAGE ERROR",e.message));
 await page.goto("http://127.0.0.1:"+server.address().port+"/",{waitUntil:"networkidle0"});
 // Actual browser CPU inference, not simulated landmark output.
 const report=await page.evaluate(async fixture=>{
  const {createTracker}=await import("./app.mjs");const {face,lib}=await createTracker("IMAGE");try{const im=new Image();im.src="data:image/jpeg;base64,"+fixture;await im.decode();const r=face.detect(im);return {points:r.faceLandmarks[0]?.length,coefficients:r.faceBlendshapes[0]?.categories?.length,edges:lib.FaceLandmarker.FACE_LANDMARKS_TESSELATION.length}}finally{face.close()}
 },fixture);assert.equal(report.points,478);assert.equal(report.coefficients,52);assert(report.edges>1000);console.log("Real MediaPipe WASM CPU inference:",report);
 // Exercise real video API and avatar using an authorized public fixture stream.
 await page.evaluate(async fixture=>{const im=new Image();im.src="data:image/jpeg;base64,"+fixture;await im.decode();const c=document.createElement("canvas");c.width=640;c.height=480;const x=c.getContext("2d");x.fillStyle="#202020";x.fillRect(0,0,640,480);const z=Math.min(640/im.width,480/im.height);x.drawImage(im,(640-im.width*z)/2,(480-im.height*z)/2,im.width*z,im.height*z);const stream=c.captureStream(24);setInterval(()=>{x.drawImage(im,(640-im.width*z)/2,(480-im.height*z)/2,im.width*z,im.height*z)},42);navigator.mediaDevices.getUserMedia=async()=>stream;},fixture);
 await page.click("#start");await page.waitForFunction(()=>document.querySelector("#points").textContent==="478"&&document.querySelector("#coeffs").textContent==="52",{timeout:90000});await page.click("#calibrate");await page.click("#record");await page.waitForFunction(()=>document.querySelector("#recordTime").textContent!=="00:00",{timeout:20000});await page.click("#record");assert.equal(await page.$eval("#download",b=>b.disabled),false);await page.screenshot({path:process.env.ABL_SCREENSHOT||"/tmp/abl-motion-test.png",fullPage:true});await page.click("#stop");assert.equal(await page.$eval("#video",v=>v.srcObject),null);console.log("Real VIDEO inference, UI capture, calibration, coefficient recording and camera stop passed.");
}catch(e){console.error(e);process.exitCode=1}finally{await browser?.close();server.close()}
