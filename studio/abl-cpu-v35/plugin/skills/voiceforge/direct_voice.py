#!/usr/bin/env python3
"""Local VoiceForge vocal direction, named voices, pitch with preserved formants, inserted pauses."""
import argparse,json,os,subprocess,tempfile,wave
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent
RATE=44100
TAGS={'neutral':'','surprise':'<surprise>','joy':'<laugh>','anger':'<angry>','sadness':'<sad>','fatigue':'<sigh>'}
def read_wav(p):
    with wave.open(str(p),'rb') as f:
        if (f.getframerate(),f.getnchannels(),f.getsampwidth())!=(RATE,1,2):raise ValueError('Expected PCM16 mono 44100 Hz')
        return np.frombuffer(f.readframes(f.getnframes()),dtype='<i2').copy()
def write_wav(p,a):
    with p.open('xb') as raw:
        with wave.open(raw,'wb') as f:f.setnchannels(1);f.setsampwidth(2);f.setframerate(RATE);f.writeframes(np.asarray(a,dtype='<i2').tobytes())
def direct(runtime,plan_path,out,*,accept):
    if not accept:raise ValueError('Accept model license before synthesis')
    plan=json.loads(plan_path.read_text());voice=plan['voice'];lines=plan['lines'];speed=float(plan['speed']);steps=plan['steps'];pitch=float(plan['pitch_semitones']);pause=plan['pause_ms'];emotion=plan.get('emotion','neutral');tag=plan.get('experimental_tag',False)
    if not isinstance(voice,str) or len(voice)!=2 or voice[0] not in 'FM' or voice[1] not in '12345' or not .75<=speed<=1.25 or not isinstance(steps,int) or not 5<=steps<=20 or not -4<=pitch<=4 or not isinstance(pause,int) or not 0<=pause<=1000 or emotion not in TAGS or not isinstance(lines,list) or not 1<=len(lines)<=12 or any(not isinstance(s,str) or not s.strip() or len(s)>280 or '<' in s or '>' in s for s in lines) or not isinstance(tag,bool):raise ValueError('Invalid direction plan')
    if out.suffix.lower()!='.wav' or out.exists() or out.with_suffix('.direction.json').exists():raise ValueError('New WAV output required')
    out.parent.mkdir(parents=True,exist_ok=True);sid=int(voice[1])-1+(5 if voice[0]=='M' else 0)
    with tempfile.TemporaryDirectory(prefix='voiceforge_') as td:
        p=Path(td);spoken=lines.copy();pieces=[];timeline=[];pos=0
        if tag and TAGS[emotion]:spoken[0]=TAGS[emotion]+' '+spoken[0]
        for i,text in enumerate(spoken):
            src=p/f'line_{i}.wav'
            subprocess.run(['node',str(HERE/'direct_supertonic.cjs'),'--accept-license',str(sid),str(speed),str(steps),str(src),text],env={**os.environ,'ABL_VOICE_RUNTIME':str(runtime.resolve())},check=True)
            a=read_wav(src);peak=float(np.max(np.abs(a.astype(np.float32))));active=np.flatnonzero(np.abs(a.astype(np.float32))>max(50,peak*.012))
            if not len(active):raise ValueError('Silent line')
            margin=round(.025*RATE);a=a[max(0,active[0]-margin):min(len(a),active[-1]+margin+1)];n=len(a)
            if pitch:
                trim=p/f'trim_{i}.wav';shift=p/f'shift_{i}.wav';write_wav(trim,a);factor=2**(pitch/12)
                subprocess.run(['ffmpeg','-nostdin','-v','error','-n','-i',str(trim),'-af',f'rubberband=tempo=1:pitch={factor:.10f}:formant=preserved:pitchq=quality,apad,atrim=end_sample={n}','-ar',str(RATE),'-ac','1','-c:a','pcm_s16le',str(shift)],check=True)
                a=read_wav(shift)
                if len(a)!=n:raise ValueError('Pitch duration mismatch')
            fade=min(round(.008*RATE),len(a)//2)
            if fade:a[:fade]=np.rint(a[:fade]*np.linspace(0,1,fade)).astype(np.int16);a[-fade:]=np.rint(a[-fade:]*np.linspace(1,0,fade)).astype(np.int16)
            timeline.append({'text':lines[i],'engine_text':text,'start_sample':pos,'end_sample':pos+len(a),'duration_sec':len(a)/RATE});pieces.append(a);pos+=len(a)
            if i<len(lines)-1:
                gap=round(pause*RATE/1000);pieces.append(np.zeros(gap,dtype=np.int16));pos+=gap
        audio=np.concatenate(pieces);write_wav(out,audio)
        report={'voice':voice,'voice_id':sid,'speed':speed,'steps':steps,'requested_emotion':emotion,'experimental_tag':tag,'emotion_perceptually_verified':False,'pitch_semitones':pitch,'pitch_method':'FFmpeg Rubber Band, preserved formants, tempo=1','inserted_pause_ms':pause,'timeline':timeline,'duration':len(audio)/RATE,'sample_rate':RATE,'samples':len(audio),'synthetic':True}
        out.with_suffix('.direction.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));return report
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--runtime',type=Path,required=True);p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--accept-license',action='store_true');a=p.parse_args();print(json.dumps(direct(a.runtime,a.plan,a.output,accept=a.accept_license),ensure_ascii=False))
