// ABL: CPU preview/export wrapper. Original Rigby2D code performs all rendering.
import fs from 'node:fs';
import {once} from 'node:events';
import {spawn} from 'node:child_process';
import {mkdtemp,writeFile,rm} from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import {Skeleton} from '../moteur/src/core/model.js';
import {Pose} from '../moteur/src/core/pose.js';
import {unzip} from '../moteur/src/editor/zip.js';
import {decodePng} from '../moteur/src/mcp/png.js';
import {imageLookup} from '../moteur/src/core/draw.js';
import {SoftRenderer} from '../moteur/src/editor/raster.js';
const [input,output,name,fpsArg,startArg,endArg,widthArg,crfArg,smoothArg]=process.argv.slice(2);
if(!input||!output)throw new Error('Usage: node render_cpu.mjs project.rigby output.mp4 [animation] [max_seconds]');
const entries=unzip(fs.readFileSync(input));const doc=Skeleton.fromJson(new TextDecoder().decode(entries.get('project.json')));
if(doc.validate())throw new Error(doc.validate());
const anim=name?doc.animations.find(a=>a.name===name):doc.animations[0];if(!anim)throw Error('Animation introuvable');
const s=doc.settings,fr=s.frame;if(!fr||fr.camera||doc.scene)throw Error('Ce wrapper CPU accepte un cadrage fixe, un seul squelette. Utiliser le studio complet pour caméra, scènes multi-acteurs et effets film.');
const W=Number(widthArg)||s.width,H=Math.round(s.height*W/s.width/2)*2,fps=Number(fpsArg)||s.fps;if(W%2||H%2)throw Error('Dimensions paires nécessaires pour H264');
const total=Math.round(anim.duration*fps),start=Number(startArg)||0,end=Number(endArg)<0?total:Number(endArg),N=end-start;
if(!Number.isInteger(start)||!Number.isInteger(end)||start<0||end>total||N<1||fps<=0)throw Error('Plage invalide');
const tex=new Map([...entries].filter(([k])=>k.startsWith('images/')&&k.endsWith('.png')).map(([k,v])=>[k.slice(7,-4),decodePng(v)]));
const pose=new Pose(doc),lookup=imageLookup(tex);const ren=new SoftRenderer(W,H,{x0:fr.x-s.width*fr.scale/2,y1:fr.y+s.height*fr.scale/2,scale:fr.scale*s.width/W},{smooth:smoothArg!=="0"});
const temp=await mkdtemp(path.join(os.tmpdir(),'abl-rigby-'));
try{
 const args=['-hide_banner','-loglevel','error','-y','-f','rawvideo','-pixel_format','rgba','-video_size',`${W}x${H}`,'-framerate',String(fps),'-i','-'];
 args.push('-c:v','libx264','-pix_fmt','yuv420p','-preset','fast','-crf',crfArg||'18','-movflags','+faststart',output);
 const ff=spawn(process.env.FFMPEG||'ffmpeg',args,{stdio:['pipe','inherit','inherit']});const done=once(ff,'close');ff.stdin.on('error',()=>{});
 for(let i=0;i<N;i++){pose.reset(doc);pose.apply(doc,anim,(i+start)/fps,1);pose.updateWorld(doc);ren.clear();ren.drawSkeleton(doc,pose,lookup);if(!ff.stdin.write(Buffer.from(ren.resolve())))await once(ff.stdin,'drain');if(i%60===0)console.log('RIGBY2D',i,'/',N);}
 ff.stdin.end();const [code]=await done;if(code!==0)throw Error('FFmpeg exit '+code);console.log('OK',N,'images natives',output);
}finally{await rm(temp,{recursive:true,force:true});}
