// ABL: CPU preview/export wrapper. Original Rigby2D code performs all rendering.
import fs from 'node:fs';
import {once} from 'node:events';
import {spawn} from 'node:child_process';
import {mkdtemp,writeFile,rm} from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import {Skeleton} from './src/core/model.js';
import {Pose} from './src/core/pose.js';
import {unzip} from './src/editor/zip.js';
import {decodePng} from './src/mcp/png.js';
import {imageLookup} from './src/core/draw.js';
import {SoftRenderer} from './src/editor/raster.js';
const [input,output,name,limit]=process.argv.slice(2);
if(!input||!output)throw new Error('Usage: node render_cpu.mjs project.rigby output.mp4 [animation] [max_seconds]');
const entries=unzip(fs.readFileSync(input));const doc=Skeleton.fromJson(new TextDecoder().decode(entries.get('project.json')));
if(doc.validate())throw new Error(doc.validate());
const anim=name?doc.animations.find(a=>a.name===name):doc.animations[0];if(!anim)throw Error('Animation introuvable');
const s=doc.settings,fr=s.frame;if(!fr||fr.camera||doc.scene)throw Error('Ce wrapper CPU accepte un cadrage fixe, un seul squelette. Utiliser le studio complet pour caméra, scènes multi-acteurs et effets film.');
const W=s.width,H=s.height,fps=s.fps;if(W%2||H%2)throw Error('Dimensions paires nécessaires pour H264');
const N=Math.min(Math.round(anim.duration*fps),limit?Math.max(1,Math.floor(Number(limit)*fps)):Infinity);if(!Number.isFinite(N)||N<1)throw Error('Durée invalide');
const tex=new Map([...entries].filter(([k])=>k.startsWith('images/')&&k.endsWith('.png')).map(([k,v])=>[k.slice(7,-4),decodePng(v)]));
const pose=new Pose(doc),lookup=imageLookup(tex);const ren=new SoftRenderer(W,H,{x0:fr.x-W*fr.scale/2,y1:fr.y+H*fr.scale/2,scale:fr.scale},{smooth:true});
const temp=await mkdtemp(path.join(os.tmpdir(),'abl-rigby-'));
try{
 const args=['-hide_banner','-loglevel','error','-y','-f','rawvideo','-pixel_format','rgba','-video_size',`${W}x${H}`,'-framerate',String(fps),'-i','-'];
 const tracks=doc.audio.filter(a=>a.animation===anim.name);if(tracks.length>1)throw Error('Ce wrapper ne mixe pas plusieurs pistes; utiliser le studio graphique.');if(tracks.length===1){const t=tracks[0];if(t.offset!==0||t.volume!==1)throw Error('Ce wrapper accepte une piste audio à offset 0, volume 1.');const v=entries.get('audio/'+t.sound);if(!v)throw Error('Piste audio absente');const p=path.join(temp,path.basename(t.sound));await writeFile(p,v);args.push('-i',p,'-map','0:v','-map','1:a','-c:a','aac','-b:a','160k','-t',String(N/fps));}
 args.push('-c:v','libx264','-pix_fmt','yuv420p','-preset','fast','-crf','19','-movflags','+faststart',output);
 const ff=spawn(process.env.FFMPEG||'ffmpeg',args,{stdio:['pipe','inherit','inherit']});const done=once(ff,'close');ff.stdin.on('error',()=>{});
 for(let i=0;i<N;i++){pose.reset(doc);pose.apply(doc,anim,i/fps,1);pose.updateWorld(doc);ren.clear();ren.drawSkeleton(doc,pose,lookup);if(!ff.stdin.write(Buffer.from(ren.resolve())))await once(ff.stdin,'drain');if(i%60===0)console.log('RIGBY2D',i,'/',N);}
 ff.stdin.end();const [code]=await done;if(code!==0)throw Error('FFmpeg exit '+code);console.log('OK',N,'images natives',output);
}finally{await rm(temp,{recursive:true,force:true});}
