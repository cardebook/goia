import sys, time, wave, json, subprocess, hashlib
from pathlib import Path
from piper import PiperVoice, SynthesisConfig
import numpy as np
import soundfile as sf
from huggingface_hub import hf_hub_download
text="Gabriel traversait les ruelles désertes. La pluie avait cessé, mais les pavés brillaient encore. Il regarda la porte et respira profondément. — Qui est là ? demanda une voix tremblante. — C'est moi, Gabriel. Je suis revenu. Enfin, la porte s'ouvrit. Il sourit."
group=sys.argv[1]
out=Path("output");out.mkdir(exist_ok=True)
(out/"texte.txt").write_text(text,encoding="utf-8")
def model(name,quality):
    stem=f"fr_FR-{name}-{quality}"
    prefix=f"fr/fr_FR/{name}/{quality}/"
    root=Path("models");root.mkdir(exist_ok=True)
    for suffix in [".onnx",".onnx.json"]:
        src=hf_hub_download("rhasspy/piper-voices",prefix+stem+suffix,revision="10eb5c756ae21b759c8344d54aef86f9399ae92d")
        dest=root/(stem+suffix)
        if not dest.exists():dest.symlink_to(Path(src).resolve())
    card=hf_hub_download("rhasspy/piper-voices",prefix+"MODEL_CARD",revision="10eb5c756ae21b759c8344d54aef86f9399ae92d")
    (out/(stem+"_MODEL_CARD.txt")).write_text(Path(card).read_text())
    t=time.monotonic()
    v=PiperVoice.load(root/(stem+".onnx"),use_cuda=False)
    return v,time.monotonic()-t
reports=[]
def generate(v,label,sid,load):
    t=time.monotonic()
    path=out/(label+".wav")
    with wave.open(str(path),"wb") as w:
        v.synthesize_wav(text,w,syn_config=SynthesisConfig(speaker_id=sid,normalize_audio=False))
    elapsed=time.monotonic()-t
    a,sr=sf.read(path)
    assert a.size and np.isfinite(a).all() and np.max(np.abs(a))>.0001
    r=dict(voice=label,speaker_id=sid,duration_seconds=len(a)/sr,sample_rate=sr,generation_seconds=elapsed,load_seconds=load,postprocessing=False)
    reports.append(r);print(r,flush=True)
if group.startswith("mls"):
    v,load=model("mls","medium")
    ids=sorted(v.config.speaker_id_map.items(),key=lambda x:x[1])
    # Spread the first listening selection evenly across the 125 French corpus speakers.
    chosen=ids[::5]
    i=int(group[-1])
    for key,sid in chosen[i*5:(i+1)*5]:
        generate(v,"piper_mls_"+key,sid,load)
elif group=="upmc":
    v,load=model("upmc","medium")
    for key,sid in sorted(v.config.speaker_id_map.items()):
        generate(v,"piper_upmc_"+key,sid,load)
else:
    name,quality=group.split("_")
    v,load=model(name,quality)
    generate(v,"piper_"+name,None,load)
(out/"report.json").write_text(json.dumps(reports,indent=2))
