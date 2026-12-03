import json, os, subprocess, time
from pathlib import Path
import numpy as np
import soundfile as sf
text = "La pluie avait cessé peu avant minuit. Dans les ruelles désertes, les dernières lanternes éclairaient les pavés humides. Gabriel avançait lentement, une lettre serrée contre sa poitrine. Depuis vingt ans, il attendait ce moment.\n\nAu bout de la rue, une vieille maison semblait endormie. Il hésita, puis frappa trois coups à la porte.\n\n— Qui est là ? demanda une voix tremblante.\n\n— C'est moi, Gabriel. Je suis revenu.\n\nUn silence s'installa. La porte s'ouvrit enfin, et une femme apparut. Elle le regarda longtemps, incapable de prononcer un seul mot.\n\n— Tu es vivant ? murmura-t-elle.\n\nIl sourit. Il avait imaginé cette rencontre des centaines de fois, mais aucun discours ne lui semblait désormais nécessaire.\n\n— Pardonne-moi de t'avoir fait attendre.\n\nElle posa doucement sa main sur son épaule. Au loin, les cloches de la ville sonnèrent minuit. Pour la première fois depuis bien longtemps, Gabriel eut le sentiment d'être véritablement chez lui."
out=Path("output");out.mkdir(exist_ok=True)
path=out/"pocket_javert_1min.wav"
(out/"texte.txt").write_text(text,encoding="utf-8")
start=time.monotonic()
subprocess.run(["pocket-tts","generate","--language","french_24l","--voice","javert","--device","cpu","--text",text,"--output-path",str(path)],check=True)
audio,sr=sf.read(path)
assert audio.size and np.isfinite(audio).all() and np.max(np.abs(audio))>0.0001
report=dict(engine="pocket",voice="javert",duration_seconds=len(audio)/sr,sample_rate=sr,elapsed_seconds=time.monotonic()-start,device="cpu",postprocessing=False,review="Listening required")
(out/"pocket_javert_1min.json").write_text(json.dumps(report,indent=2))
print(report,flush=True)
