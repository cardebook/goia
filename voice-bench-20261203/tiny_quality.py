import os,sys,time,json,math,hashlib
from pathlib import Path
import numpy as np
import soundfile as sf
import torch
from huggingface_hub import HfApi,hf_hub_download
torch.set_num_threads(4)
torch.set_num_interop_threads(1)
from tiny_voca import infer
family,voice=sys.argv[1:3]
repos={"tiny5":("ymelka/tiny-voca-french","tiny-voca-french.pt"),"tiny2":("DanielSuncost/tiny-voca-fr","tiny-voca-fr.pt")}
repo,filename=repos[family]
t=time.monotonic()
revision=HfApi().model_info(repo).sha
checkpoint=Path(hf_hub_download(repo,filename,revision=revision))
with checkpoint.open("rb") as f: digest=hashlib.file_digest(f,"sha256").hexdigest()
if hasattr(infer,"match_frontend"): infer.match_frontend(checkpoint)
model=infer.load_model(checkpoint,device="cpu")
assert voice in model.config.speakers,model.config.speakers
load_s=time.monotonic()-t
sr=model.config.sample_rate
assert sr==24000
vocoder=model.vocoder
idx=model.config.speakers.index(voice)
out=Path("output");out.mkdir(exist_ok=True)
short="Gabriel traversait les ruelles désertes. La pluie avait cessé, mais les pavés brillaient encore. Il regarda la porte et respira profondément. — Qui est là ? demanda une voix tremblante. — C'est moi, Gabriel. Je suis revenu. Enfin, la porte s'ouvrit. Il sourit."
long=Path("voice-bench-20261203/chapitre_original.txt").read_text(encoding="utf-8")
(out/"texte_court.txt").write_text(short,encoding="utf-8")
(out/"texte_long.txt").write_text(long,encoding="utf-8")
original_table=vocoder.aperiodicity.detach().clone() if hasattr(vocoder,"aperiodicity") else None
original_share=float(original_table[idx,-1]) if original_table is not None else 0.0
profiles=[("origine",None),("mixte_leger",0.25),("mixte_renforce",0.65)]
def configure(share):
    if original_table is not None:
        with torch.no_grad():
            vocoder.aperiodicity.copy_(original_table)
            if share is not None:
                freq=torch.linspace(0,sr/2,vocoder.aperiodicity.shape[-1],device=vocoder.aperiodicity.device)
                vocoder.aperiodicity[idx].copy_(((freq-1000)/500).clamp(0,1)*share)
    else:
        vocoder.abl_share=0.0 if share is None else share
def stats(a):
    peak=float(np.max(np.abs(a)))
    rms=float(np.sqrt(np.mean(a.astype(np.float64)**2)))
    return {"peak_dbfs":20*math.log10(max(peak,1e-12)),"rms_dbfs":20*math.log10(max(rms,1e-12)),"samples_above_full_scale":int(np.count_nonzero(np.abs(a)>1))}
report=[]
def run(txt,kind,profile,share):
    configure(share)
    t=time.monotonic()
    with torch.inference_mode():
        audio,spoken=infer.speak_text(model,txt,voice,speed=1.,pitch_shift=0.,seed=42,peak=None)
    elapsed=time.monotonic()-t
    a=audio.detach().cpu().numpy().reshape(-1).astype(np.float32)
    assert a.size and np.isfinite(a).all() and np.max(np.abs(a))>.0001
    raw=stats(a)
    # Equal conservative RMS target across A/B/C for unbiased listening, peak ceiling -3 dBFS.
    gain=min(10**(-23/20)/max(np.sqrt(np.mean(a.astype(np.float64)**2)),1e-12),10**(-3/20)/np.max(np.abs(a)))
    b=a*gain
    path=out/(family+"_"+voice+"_"+kind+"_"+profile+".wav")
    sf.write(path,b,sr,subtype="PCM_16")
    item=dict(file=path.name,family=family,voice=voice,profile=profile,original_share=original_share,share=share,duration_seconds=len(b)/sr,synthesis_seconds=elapsed,rtf=elapsed/(len(b)/sr),sample_rate=sr,utterances=len(spoken),words=len(txt.split()),raw=raw,master=stats(b),gain_db=20*math.log10(gain),source_revision=revision,checkpoint_sha256=digest,load_seconds=load_s)
    report.append(item);print(json.dumps(item),flush=True)
    (out/"report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
for profile,share in profiles:run(short,"court",profile,share)
if voice in ("M1","FR_M1"):
    for profile,share in (profiles[0],profiles[2]):run(long,"chapitre",profile,share)
