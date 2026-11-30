#!/usr/bin/env python3
"""ABL optional pipeline. Never edits the master .rigby. Python 3.10+."""
import argparse, bisect, copy, importlib.util, json, math, os, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
ENGINE=ROOT/'moteur'
def load(path): return json.loads(Path(path).read_text(encoding='utf-8'))
def dump(path,obj): Path(path).write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def require(c):
 p=shutil.which(c)
 if not p: raise RuntimeError(f'{c} absent : installer localement avant utilisation')
 return p
def run(cmd): subprocess.run([str(x) for x in cmd],check=True)
def project(path):
 with zipfile.ZipFile(path) as z: return json.loads(z.read('project.json'))
def animation(p,name):
 a=p['animations']; return next(x for x in a if x['name']==name) if name else a[0]
def save(src,out,p):
 src,out=Path(src),Path(out)
 if out.resolve()==src.resolve() or out.exists(): raise ValueError('Choisir un nouveau .rigby inexistant')
 out.parent.mkdir(parents=True,exist_ok=True)
 try:
  with zipfile.ZipFile(src) as z,zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as w:
   for n in z.namelist():
    if n!='project.json': w.writestr(n,z.read(n))
   w.writestr('project.json',json.dumps(p,ensure_ascii=False,separators=(',',':'),allow_nan=False))
  run([require('node'),ENGINE/'bin/rigby.js','validate',out,'--json'])
 except BaseException:
  out.unlink(missing_ok=True);raise

def track(a,group,index,key):
 for t in a.setdefault(group,[]):
  if t[key]==index:return t
 t={key:index};a[group].append(t);return t

def active(keys,t,default):
 i=bisect.bisect_right([k['time'] for k in keys],t)-1
 return keys[i]['value'] if i>=0 else default

def lips(a):
 p=project(a.project); anim=animation(p,a.animation); cfg=load(a.mapping)
 cues=load(a.cues)['mouthCues']; slot=next(i for i,s in enumerate(p['slots']) if s['name']==cfg['slot']); s=p['slots'][slot]
 mapping=cfg['shapes']; available={x['name'] for x in s['attachments']}
 if any(v is not None and v not in available for v in mapping.values()):raise ValueError('Visème absent du slot : vérifier mapping')
 if not cues: raise ValueError('Aucun visème')
 start=a.offset+float(cues[0]['start']);end=a.offset+float(cues[-1]['end'])
 if start<0 or end>anim['duration']+1e-6 or end<=start:raise ValueError('Plage hors animation')
 tl=track(anim,'slots',slot,'slot');old=tl.get('attachment',[]); restore=active(old,end,s.get('attachment'))
 new=[];last=-1
 for c in cues:
  t=a.offset+float(c['start']); e=a.offset+float(c['end'])
  if t<last-1e-6 or e<=t:raise ValueError('Cues non ordonnées')
  if c['value'] not in mapping:raise ValueError('Visème non mappé : '+c['value'])
  if last>=0 and t>last+1e-6:new.append({'time':last,'value':mapping.get('X'),'curve':'stepped'})
  new.append({'time':t,'value':mapping[c['value']],'curve':'stepped'});last=e
 tl['attachment']=sorted([k for k in old if k['time']<start or k['time']>end]+new+[{'time':end,'value':restore,'curve':'stepped'}],key=lambda k:k['time'])
 save(a.project,a.out,p)

def rhubarb(a):
 with tempfile.TemporaryDirectory() as td:
  wav=Path(td)/'voice.wav';run([require('ffmpeg'),'-v','error','-y','-i',a.audio,'-ac','1','-ar','16000',wav]);run([require('rhubarb'),'-r',a.recognizer,'-f','json','-o',a.out,wav])

def capture(a):
 import cv2, mediapipe as mp
 from mediapipe.tasks.python import vision, BaseOptions
 if not Path(a.model).is_file():raise ValueError('Modèle pose_landmarker.task local requis')
 cap=cv2.VideoCapture(a.video);fps=cap.get(cv2.CAP_PROP_FPS)
 if not cap.isOpened() or fps<=0:raise ValueError('Vidéo illisible')
 opts=vision.PoseLandmarkerOptions(base_options=BaseOptions(model_asset_path=a.model),running_mode=vision.RunningMode.VIDEO,num_poses=1)
 frames=[];i=0
 try:
  with vision.PoseLandmarker.create_from_options(opts) as detector:
   while True:
    ok,bgr=cap.read()
    if not ok:break
    h,w=bgr.shape[:2]; img=mp.Image(image_format=mp.ImageFormat.SRGB,data=cv2.cvtColor(bgr,cv2.COLOR_BGR2RGB)); t=i/fps
    r=detector.detect_for_video(img,round(t*1000)); pts=r.pose_landmarks[0] if r.pose_landmarks else []
    frames.append({'time':t,'points':[[v.x*w,-v.y*h,float(v.visibility or 0)] for v in pts]});i+=1
 finally:cap.release()
 dump(a.out,{'format':'abl-pose/1','fps':fps,'coordinates':'pixels y-up','frames':frames})

def unwrap(vals):
 out=[vals[0]]
 for v in vals[1:]:out.append(out[-1]+(v-out[-1]+180)%360-180)
 return out

def smooth(vals,r):
 if r<=0:return vals
 return [sum(vals[max(0,min(len(vals)-1,i+j))]*(r+1-abs(j)) for j in range(-r,r+1))/(r+1)**2 for i in range(len(vals))]

def retarget(a):
 p=project(a.project); anim=animation(p,a.animation); data=load(a.motion); cfg=load(a.mapping); frames=data['frames']
 if len(frames)<2:raise ValueError('Au moins deux images de capture')
 times=[float(f['time'])+a.offset for f in frames]
 if times[0]<0 or times[-1]>anim['duration']+1e-6 or any(y<=x for x,y in zip(times,times[1:])):raise ValueError('Plage capture incompatible')
 names={b['name']:i for i,b in enumerate(p['bones'])}; constrained={b for ik in p.get('ik',[]) for b in ik['bones']}
 for m in cfg['bones']:
  idx=names[m['bone']]
  if idx in constrained:raise ValueError('Os IK : piloter sa cible avec un adaptateur dédié, pas sa rotation')
  angles=[];valid=0
  def segment(pts,pair):
   i,j=pair;x,y=pts[i],pts[j]
   if min(x[2],y[2])<cfg.get('confidence',.65) or math.hypot(y[0]-x[0],y[1]-x[1])<1e-6:raise ValueError('low confidence')
   return math.degrees(math.atan2(y[1]-x[1],y[0]-x[0]))
  for f in frames:
   try:
    angle=segment(f['points'],m['segment'])-(segment(f['points'],m['parent_segment']) if 'parent_segment' in m else 0);valid+=1;angles.append(angle)
   except (IndexError,ValueError):angles.append(None)
  if valid/len(frames)<.7:raise ValueError('Trop de points non fiables : '+m['bone'])
  known=[i for i,v in enumerate(angles) if v is not None]; un=unwrap([angles[i] for i in known]);filled=[]
  for i in range(len(angles)):
   j=bisect.bisect_right(known,i)
   if j==0:v=un[0]
   elif j==len(known):v=un[-1]
   else:
    f=(i-known[j-1])/(known[j]-known[j-1]);v=un[j-1]*(1-f)+un[j]*f
   filled.append(v)
  vals=smooth(filled,int(cfg.get('smooth_radius',2))); ref=vals[0];base=float(m.get('base_rotation',0)); lo,hi=m.get('limits',[-180,180]);gain=float(m.get('gain',1)); tl=track(anim,'bones',idx,'bone');old=tl.get('rotate',[])
  # Retarget relative changes only, in explicitly calibrated local joint coordinates.
  new=[{'time':t,'value':max(lo,min(hi,base+gain*(v-ref)))} for t,v in zip(times,vals)]
  tl['rotate']=sorted([k for k in old if k['time']<times[0] or k['time']>times[-1]]+new,key=lambda k:k['time'])
 save(a.project,a.out,p)

def mesh(a):
 import numpy as np
 import igl
 p=project(a.project);anim=animation(p,a.animation);cfg=load(a.mapping); slot=next(i for i,s in enumerate(p['slots']) if s['name']==cfg['slot']);att=next(x for x in p['slots'][slot]['attachments'] if x['name']==cfg['attachment']);
 if att.get('type')!='mesh' or len(att['vertices'])!=len(att['uvs']):raise ValueError('Maillage non pondéré uniquement ; maillages pondérés nécessitent une conversion spécifique')
 V=np.asarray(att['vertices'],dtype=float).reshape(-1,2);F=np.asarray(att['triangles'],dtype=np.int32).reshape(-1,3); b=np.asarray(cfg['anchors'],dtype=np.int32);bc=np.asarray(cfg['positions'],dtype=float)
 if len(b)<2 or bc.shape!=(len(b),2) or len(set(b))!=len(b) or min(b)<0 or max(b)>=len(V):raise ValueError('Ancres invalides')
 if not 0<=cfg['time']<=anim['duration']:raise ValueError('Temps invalide')
 # Current libigl bindings expose ARAPData and these functions; fail explicitly if unavailable.
 if hasattr(igl,'ARAP'):
  U=igl.ARAP(V,F,2,b).solve(bc,V.copy())
 else:
  d=igl.ARAPData();igl.arap_precomputation(V,F,2,b,d);U=igl.arap_solve(bc,d,V.copy())
 delta=(np.asarray(U)-V).ravel().tolist()
 tracks=anim.setdefault('deform',[]);tl=next((x for x in tracks if x['slot']==slot and x['attachment']==att['name'] and x.get('skin') is None),None)
 if tl is None:tl={'skin':None,'slot':slot,'attachment':att['name'],'keys':[]};tracks.append(tl)
 tl['keys']=sorted([k for k in tl['keys'] if abs(k['time']-cfg['time'])>1e-8]+[{'time':cfg['time'],'value':{'offset':0,'vertices':delta}}],key=lambda k:k['time']);save(a.project,a.out,p)

def polish(a):
 p=project(a.project); anim=animation(p,a.animation); cfg=load(a.mapping); selected=set(cfg['bones']); radius=int(cfg.get('radius',2)); start=float(cfg['start']); end=float(cfg['end'])
 if not 0<=start<end<=anim['duration'] or not 1<=radius<=20:raise ValueError('Plage/rayon de lissage invalide')
 names={b['name'] for b in p['bones']}
 if not selected or not selected<=names:raise ValueError('Os inconnus')
 for tr in anim.get('bones',[]):
  if p['bones'][tr['bone']]['name'] not in selected:continue
  for ch in cfg.get('channels',['rotate']):
   if ch not in ['rotate','translate']:raise ValueError('Canal invalide')
   keys=[k for k in tr.get(ch,[]) if start<=k['time']<=end]
   if len(keys)<3:continue
   if any(k.get('curve')=='stepped' for k in keys):raise ValueError('Ne pas lisser un changement de pose discret')
   seq=[k['value'] for k in keys]
   cols=[unwrap(seq)] if ch=='rotate' else [list(c) for c in zip(*seq)]
   filtered=[smooth(c,radius) for c in cols]
   for i,k in enumerate(keys):
    w=min(1,i/radius,(len(keys)-1-i)/radius);w=w*w*(3-2*w)
    v=[c[i]*(1-w)+f[i]*w for c,f in zip(cols,filtered)]
    k['value']=v[0] if ch=='rotate' else v
 save(a.project,a.out,p)

def doctor(a):
 print(json.dumps({'executables':{x:shutil.which(x) for x in ['node','ffmpeg','ffprobe','rhubarb','blender']},'python':{x:bool(importlib.util.find_spec(x)) for x in ['mediapipe','cv2','numpy','igl']},'rigby':str(ENGINE/'bin/rigby.js')},indent=2))
def render(a):
 run([require('node'),ROOT/'modules'/'render_range.mjs',a.project,a.out,a.animation or '',str(a.fps),str(a.start),str(a.end if a.end is not None else -1),str(a.width),str(a.crf),str(int(not a.preview))])
def blender(a):
 # Render an explicitly prepared Blender scene, no implicit automatic conversion of .rigby.
 run([require('blender'),'--background',a.blend,'--render-output',a.out,'--render-anim'])
def audit(a):
 p=project(a.project);anim=animation(p,a.animation);rows=[]
 for t in anim.get('bones',[]):
  keys=t.get('rotate',[]);speeds=[]
  for x,y in zip(keys,keys[1:]):
   dt=y['time']-x['time'];d=(y['value']-x['value']+180)%360-180
   if dt>0:speeds.append((abs(d/dt),y['time']))
  if speeds:
   speed,time=max(speeds);rows.append({'bone':p['bones'][t['bone']]['name'],'max_deg_s':round(speed,2),'time':time,'flag':speed>a.threshold})
 dump(a.out,{'animation':anim['name'],'threshold_deg_s':a.threshold,'note':'Heuristic local rotation speed; cuts and intentional rapid movements may flag. Not anatomical validation.','bones':rows})

def main():
 parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='cmd',required=True)
 def command(name,fn,args,opts=()):
  q=sub.add_parser(name);q.set_defaults(fn=fn)
  for k in args:q.add_argument(k)
  for k,kw in opts:q.add_argument(k,**kw)
 anim=('--animation',{})
 command('doctor',doctor,[])
 command('capture',capture,['video','model','out'])
 command('retarget',retarget,['project','motion','mapping','out'],[anim,('--offset',{'type':float,'default':0})])
 command('rhubarb',rhubarb,['audio','out'],[('--recognizer',{'choices':['phonetic','pocketSphinx'],'default':'phonetic'})])
 command('lips',lips,['project','cues','mapping','out'],[anim,('--offset',{'type':float,'default':0})])
 command('mesh',mesh,['project','mapping','out'],[anim])
 command('polish',polish,['project','mapping','out'],[anim])
 command('audit',audit,['project','out'],[anim,('--threshold',{'type':float,'default':360})])
 command('render',render,['project','out'],[anim,('--fps',{'type':int,'default':60}),('--start',{'type':int,'default':0}),('--end',{'type':int}),('--width',{'type':int,'default':0}),('--crf',{'type':int,'default':18}),('--preview',{'action':'store_true'})])
 command('blender',blender,['blend','out'])
 a=parser.parse_args()
 try:a.fn(a)
 except Exception as e:parser.exit(1,f'ABL: {e}\n')
if __name__=='__main__':main()
