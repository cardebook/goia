#!/usr/bin/env python3
"""DirectorForge V33 music bridge. Typed plans only, no generated commands."""
import argparse,json,re,subprocess,sys
from pathlib import Path
from autonomous import Model,load,save,sha,parse,Project
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'music-forge'))
from musicforge import validate_plan,compose,mix,stats
MUSIC_RE=r'\b(?:musique[s]?|musical[e]?|chanson[s]?|instrumental[e]?|soundtrack|bande[- ]son|bande originale|bgm|music|score)\b'
NEG_RE=r'\b(?:sans|pas de|aucune?)\s+(?:la\s+|de\s+)?(?:musique|bande[- ]son|chanson|music)\b'
def music_requested(text):return bool(re.search(MUSIC_RE,text,re.I) and not re.search(NEG_RE,text,re.I))
def plan_music(model,request,video_seconds=None):
    system='Tu es le compositeur original de DirectorForge. JSON strict seulement. Ne produis jamais de code ni de nom de fichier. Compose une musique originale, sans imiter une chanson existante.'
    prompt='Return exactly 8 keys: caption (English musical description: mood, genre, instrumentation, structure), duration (number, 10 to 60 seconds), bpm (integer 40–220), keyscale (e.g. C major, A minor), timesignature (string 2,3,4,6), lyrics (string [Instrumental] unless user requests vocals and lyrics), vocal_language (unknown for instrumental, fr for French), seed (positive integer). Follow requested duration, tempo and instruments. User request: '+request
    if video_seconds is not None:prompt+='\nThis is a background instrumental score, with no vocals, for a film lasting '+str(video_seconds)+' seconds. Generate at least the film duration (minimum 10s).'
    for _ in range(3):
        try:
            p=parse(model.ask(system,prompt,tokens=700))
            if not isinstance(p,dict):raise ValueError('Object required')
            if isinstance(p.get('caption'),dict):
                cap=p['caption'];p['caption']=', '.join(str(cap[k]) for k in ('mood','genre','instrumentation','structure') if isinstance(cap.get(k),str)) or cap.get('English','')
            if isinstance(p.get('timesignature'),str) and re.fullmatch(r'[2346]/[48]',p['timesignature']):p['timesignature']=p['timesignature'].split('/')[0]
            if isinstance(p.get('lyrics'),str) and p['lyrics'].strip().lower() in ('','instrumental','[instrumental]'):p['lyrics']='[Instrumental]'
            if not isinstance(p.get('caption'),str):raise ValueError('Caption must be text')
            dur=re.search(r'\b(\d+(?:[.,]\d+)?)\s*(?:secondes?|seconds?|s)\b',request,re.I)
            if video_seconds is not None:p['duration']=max(10.,video_seconds);p['lyrics']='[Instrumental]';p['vocal_language']='unknown'
            elif dur:p['duration']=float(dur[1].replace(',','.'))
            bpm=re.search(r'\b(\d+)\s*bpm\b',request,re.I)
            if bpm:p['bpm']=int(bpm[1])
            if re.search(r'\binstrumental[e]?\b|sans (?:voix|paroles|chant)',request,re.I):p['lyrics']='[Instrumental]';p['vocal_language']='unknown'
            return validate_plan(p)
        except (ValueError,TypeError) as e:prompt+='\nCorrect schema error: '+str(e)
    raise ValueError('Music planning failed')
def run(request,cfg,root,plan_only=False):
    root=Path(root).resolve();root.mkdir(parents=True,exist_ok=False);events=[];artifacts={}
    def status(state,**kw):save(root/'status.json',{'state':state,'request':request,'events':events,'artifacts':artifacts,**kw})
    def add(key,p):
        p=Path(p).resolve()
        if not p.is_relative_to(root) or not p.is_file():raise ValueError('Bad output')
        artifacts[key]={'path':str(p.relative_to(root)),'sha256':sha(p),'bytes':p.stat().st_size}
    def stage(name):events.append({'stage':name});status('RUNNING',stage=name)
    status('PLANNING')
    try:
        model=Model(cfg,root)
        video=bool(re.search(r'\b(?:vid[ée]o|film|dessin anim[ée]|animation|clip)\b',request,re.I)) and not bool(re.search(r'\b(?:musique|chanson|bande originale|bande[- ]son)\b.{0,90}\b(?:pour|de|du|d[’\']un)\s+(?:un[e]?\s+|le\s+|la\s+)?(?:vid[ée]o|film|dessin anim[ée]|animation|clip)\b',request,re.I))
        if re.search(r'\b(?:vid[ée]o|film|dessin anim[ée]|animation|clip)\b',request,re.I) and re.search(r'\b(?:parl\w*|dit|dire|dialogue|prononce|r[ée]plique)\b',request,re.I):video=True
        if video and (re.search(r'\b3d\b|triposr|sprites?|atlas',request,re.I) or not re.search(r'\b(?:parl\w*|dit|dire|dialogue|prononce|r[ée]plique)\b',request,re.I)):
            raise ValueError('Soundtrack orchestration is supported for a talking 2D portrait; for another visual route provide a finished video to the MusicForge mixer. No substitution.')
        plan=plan_music(model,request,10 if video else None);save(root/'music_plan.json',plan);add('music_plan',root/'music_plan.json')
        save(root/'plan.json',{'route':'talk2d_music' if video else 'music','music':plan});add('plan',root/'plan.json')
        if plan_only:status('PLANNED',plan=plan);return 0
        for key in ('ace_runtime','ace_models'):
            if not cfg.get(key):raise ValueError('ACE-Step runtime not configured: '+key)
        if video:
            stage('talk2d');visual=Project(root/'visual',cfg,request);visual.execute()
            st=load(visual.root/'status.json')
            if st['state']!='COMPLETED' or not all(k in st['artifacts'] for k in ('final','master','silent')):raise ValueError('Visual workflow did not complete')
            for k in ('master','silent','final'):
                rec=st['artifacts'][k];p=(visual.root/rec['path']).resolve()
                if not p.is_relative_to(visual.root) or sha(p)!=rec['sha256']:raise ValueError('Visual integrity failed')
                add('visual_'+k,p)
            voice=visual.root/st['artifacts']['master']['path'];silent=visual.root/st['artifacts']['silent']['path'];sec=stats(voice)['seconds'];plan['duration']=max(10.,sec);validate_plan(plan);save(root/'executed_music_plan.json',plan);add('executed_music_plan',root/'executed_music_plan.json')
        stage('musicforge');track=compose(plan,cfg['ace_runtime'],cfg['ace_models'],root/'music');add('music',track);add('music_report',track.parent/'music_report.json')
        if video:
            stage('mix');master=root/'mixed_master.wav';mix(master,sec,voice,track);add('mix',master);add('mix_report',master.with_suffix('.mix.json'))
            stage('cinemaforge');final=root/'film.mp4';subprocess.run([sys.executable,str(Path(cfg['skills_root'])/'cinemaforge/master_audio.py'),str(silent),str(master),str(final)],check=True,timeout=180);add('final',final);add('master_report',final.with_suffix('.mp4.master.json'));result=artifacts['final']
        else:result=artifacts['music']
        status('COMPLETED',result=result,limits=['Music style/tempo/key are requested conditioning, not objectively certified','Music generated locally by ACE-Step','Separate music and dialogue masters retained']);return 0
    except Exception as e:status('BLOCKED',error=str(e));print('BLOCKED:',e,flush=True);return 1

def main():
    p=argparse.ArgumentParser();p.add_argument('request');p.add_argument('--config',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--accept-model-licenses',action='store_true');p.add_argument('--plan-only',action='store_true');a=p.parse_args()
    if not a.accept_model_licenses:p.error('Model license acceptance required')
    from forge3d import environment_requested,execute,plan_environment
    if environment_requested(a.request):
        try:
            if a.plan_only:
                a.output.mkdir(parents=True,exist_ok=False)
                plan=plan_environment(a.request)
                save(a.output/'plan.json',plan);save(a.output/'status.json',{'state':'PLANNED','plan':plan})
            else:execute({'kind':'environment','request':a.request},load(a.config),a.output)
            return 0
        except Exception as e:
            print('3D BLOCKED:',e,file=sys.stderr);return 1
    if not music_requested(a.request):return subprocess.call([sys.executable,str(HERE/'autonomous.py'),a.request,'--config',str(a.config),'--output',str(a.output),'--accept-model-licenses']+(['--plan-only'] if a.plan_only else []))
    cfg=load(a.config);result=run(a.request,cfg,a.output,a.plan_only)
    if cfg.get('memory_db') and not a.plan_only:
        from production_memory import record
        record(Path(cfg['memory_db']),a.output)
    return result
if __name__=='__main__':raise SystemExit(main())

