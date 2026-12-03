import os, sys, time, json
from pathlib import Path
import numpy as np
import soundfile as sf
import torch

torch.set_num_threads(min(4, os.cpu_count() or 1))
text = """Il était une fois, dans un petit village du sud de la France, un homme qui rêvait de découvrir le monde.

Un matin, alors qu'il traversait les rues de Gaillac, il aperçut une étrange lumière derrière une fenêtre.

— Mais qu'est-ce que c'est ? murmura-t-il, intrigué.

Soudain, un loup surgit de l'ombre. L'homme recula, terrifié. Pourtant, l'animal semblait vouloir lui montrer quelque chose.

— Enfin, te voilà ! s'exclama une voix mystérieuse.

Il ferma les yeux, respira profondément, puis sourit. Il comprenait désormais que cette rencontre n'était pas le fruit du hasard. Une merveilleuse aventure allait commencer."""
engine="pocket"
voice=sys.argv[1]
assert voice in {"jean","marius","javert","paul"}
out=Path("output");out.mkdir(exist_ok=True)
path=out/("pocket_"+voice+".wav")
start=time.monotonic()
if engine=="chatterbox":
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    model=ChatterboxMultilingualTTS.from_pretrained(device="cpu",t3_model="v3")
    # Three contiguous sections, no inserted pauses or changes in gain.
    p=text.split("\n\n")
    with torch.inference_mode():
        audio=torch.cat([model.generate(" ".join(p[i:i+2]),language_id="fr") for i in range(0,len(p),2)],dim=-1).detach().cpu().numpy().reshape(-1)
    sf.write(path,audio,model.sr)
elif engine=="pocket":
    import subprocess
    subprocess.run(["pocket-tts","generate","--language","french_24l","--voice",voice,"--device","cpu","--text",text,"--output-path",str(path)],check=True)
elif engine=="voxcpm2":
    from voxcpm import VoxCPM
    model=VoxCPM.from_pretrained("openbmb/VoxCPM2",load_denoiser=False,optimize=False,device="cpu")
    with torch.inference_mode():
        audio=model.generate(text=text,seed=42)
    sf.write(path,audio,model.tts_model.sample_rate)
else:
    raise ValueError(engine)
audio,sr=sf.read(path)
assert audio.size and np.isfinite(audio).all() and np.max(np.abs(audio))>0.0001
report=dict(engine=engine,voice=voice,duration_seconds=len(audio)/sr,sample_rate=sr,elapsed_seconds=time.monotonic()-start,device="cpu",postprocessing=False,review="Listening required")
(out/("pocket_"+voice+".json")).write_text(json.dumps(report,indent=2))
print(report,flush=True)
