import os,sys,time,json
from pathlib import Path
import numpy as np
import soundfile as sf
import torch
from huggingface_hub import hf_hub_download
torch.set_num_threads(4)
text="Gabriel traversait les ruelles désertes. La pluie avait cessé, mais les pavés brillaient encore. Il regarda la porte et respira profondément. — Qui est là ? demanda une voix tremblante. — C'est moi, Gabriel. Je suis revenu. Enfin, la porte s'ouvrit. Il sourit."
group=sys.argv[1]
out=Path("output");out.mkdir(exist_ok=True)
(out/"texte.txt").write_text(text,encoding="utf-8")
reports=[]
start=time.monotonic()
def save(name,a,sr,elapsed):
    if hasattr(a,"detach"):a=a.detach().cpu().numpy()
    a=np.asarray(a).reshape(-1)
    assert a.size and np.isfinite(a).all() and np.max(np.abs(a))>.0001
    sf.write(out/(name+".wav"),a,sr,subtype="PCM_16")
    r=dict(voice=name,duration_seconds=len(a)/sr,sample_rate=sr,generation_seconds=elapsed,device="cpu",postprocessing=False)
    reports.append(r);print(r,flush=True)
if group.startswith("tiny"):
    from tiny_voca.infer import load_model,speak_text
    repo,filename,voices=("ymelka/tiny-voca-french","tiny-voca-french.pt",["M1","NM","F1","GF2","SW"]) if group=="tiny5" else ("DanielSuncost/tiny-voca-fr","tiny-voca-fr.pt",["FR_M1","FR_F1"])
    ckpt=hf_hub_download(repo,filename)
    model=load_model(ckpt)
    for voice in voices:
        t=time.monotonic()
        audio,_=speak_text(model,text,voice)
        save(group+"_"+voice,audio,model.config.sample_rate,time.monotonic()-t)
elif group=="kokoro":
    from kokoro import KPipeline
    model=KPipeline(lang_code="f",device="cpu")
    import re
    # Explicit sentence boundaries avoid truncation on non-English paths.
    lines="\n".join(s.strip() for s in re.split(r"(?<=[.!?])\s+",text) if s.strip())
    t=time.monotonic()
    audio=np.concatenate([a.detach().cpu().numpy() for _,_,a in model(lines,voice="ff_siwis",speed=1.0,split_pattern=r"\n+")])
    save("kokoro_siwis",audio,24000,time.monotonic()-t)
elif group=="melo":
    from melo.api import TTS
    model=TTS(language="FR",device="cpu")
    t=time.monotonic()
    p=out/"melo_fr.wav"
    model.tts_to_file(text,model.hps.data.spk2id["FR"],str(p),speed=1.0)
    a,sr=sf.read(p)
    assert a.size and np.isfinite(a).all() and np.max(np.abs(a))>.0001
    reports.append(dict(voice="melo_fr",duration_seconds=len(a)/sr,sample_rate=sr,generation_seconds=time.monotonic()-t,device="cpu",postprocessing=False))
    print(reports[-1],flush=True)
(out/"report.json").write_text(json.dumps(dict(total_seconds=time.monotonic()-start,voices=reports),indent=2))
