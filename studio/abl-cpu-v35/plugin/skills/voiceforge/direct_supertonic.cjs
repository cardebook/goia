// ABL local adapter for the unmodified Sherpa-ONNX 2.0.3 Supertonic 3 WASM build.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const root = path.resolve(process.env.ABL_VOICE_RUNTIME || __dirname);
const dir = path.join(root,'runtime');
function fail(msg){throw new Error(msg)}
function check(){const hashes=JSON.parse(fs.readFileSync(path.join(root,'SHA256.json'),'utf8'));for(const [name,expected] of Object.entries(hashes)){const actual=crypto.createHash('sha256').update(fs.readFileSync(path.join(dir,name))).digest('hex');if(actual!==expected)fail('Integrity error: '+name);}}
function writeWave(audio,output){const n=audio.samples.length;if(!n||audio.sampleRate!==44100||!audio.samples.every(Number.isFinite))fail('Invalid audio');const peak=audio.samples.reduce((p,x)=>Math.max(p,Math.abs(x)),0);if(peak<0.0001)fail('Silent output');const b=Buffer.alloc(44+2*n);b.write('RIFF');b.writeUInt32LE(36+2*n,4);b.write('WAVEfmt ',8);b.writeUInt32LE(16,16);b.writeUInt16LE(1,20);b.writeUInt16LE(1,22);b.writeUInt32LE(audio.sampleRate,24);b.writeUInt32LE(audio.sampleRate*2,28);b.writeUInt16LE(2,32);b.writeUInt16LE(16,34);b.write('data',36);b.writeUInt32LE(n*2,40);for(let i=0;i<n;i++)b.writeInt16LE(Math.round(Math.max(-1,Math.min(1,audio.samples[i]))*32767),44+i*2);fs.writeFileSync(output,b,{flag:'wx'});return {samples:n,sample_rate:audio.sampleRate,duration:n/audio.sampleRate,peak};}
try {
 const args=process.argv.slice(2);
 if(args[0]==='--verify'){check();console.log('SHA-256 OK');process.exit(0);}
 if(args.length!==6||args[0]!=='--accept-license')fail('Usage: node speak.cjs --accept-license VOICE_ID SPEED STEPS OUTPUT.wav "Texte français" (VOICE_ID 0-9; SPEED 0.75-1.25)');
 const [,id,speedArg,stepsArg,out,text]=args;const steps=Number(stepsArg);if(!Number.isInteger(steps)||steps<5||steps>20)fail("Steps 5-20");const sid=Number(id),speed=Number(speedArg),output=path.resolve(out);
 if(!Number.isInteger(sid)||sid<0||sid>9||!Number.isFinite(speed)||speed<0.75||speed>1.25||!text.trim()||text.length>300||!output.toLowerCase().endsWith('.wav')||fs.existsSync(output))fail('Arguments invalid; text max 300 characters; output must be new .wav');
 check();process.chdir(dir);
 const {createOfflineTts}=require(path.join(dir,'sherpa-onnx-tts.js'));
 const m=require(path.join(dir,'sherpa-onnx-wasm-main-tts.js'));
 m.onRuntimeInitialized=()=>{let t;try{const start=Date.now();t=createOfflineTts(m);if(t.numSpeakers!==10)fail('Unexpected voice count');const ready=Date.now();const audio=t.generateWithConfig(text,{sid,speed,numSteps:steps,extra:{lang:'fr'}});const info=writeWave(audio,output);console.log(JSON.stringify({...info,voice_id:sid,steps,speed,language:'fr',initialization_ms:ready-start,generation_ms:Date.now()-ready,synthetic:true,output}));}catch(e){console.error(e);process.exitCode=1;}finally{if(t)t.free();}};
}catch(e){console.error(e.message);process.exitCode=1;}
