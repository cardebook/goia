import sys, subprocess, json, time
from pathlib import Path
import numpy as np
import soundfile as sf

# Same neutral test for every voice; no postprocessing.
TEXT = "Le retour de Gabriel. La pluie avait cessé peu avant minuit. Gabriel traversa les ruelles désertes, une lettre serrée contre sa poitrine. Arrivé devant la porte, il prit une profonde respiration. — Qui est là ? demanda une voix tremblante. — C'est moi, Gabriel. Je suis revenu. La porte s'ouvrit enfin."
GROUPS = {
 "male1": ["charles","george","michael"],
 "male2": ["bill_boerst","peter_yearsley","stuart_bell"],
 "male3": ["giovanni","juergen","rafael","daan"],
 "female1": ["alba","anna","azelma","caro_davy","eponine"],
 "female2": ["eve","fantine","jane","mary","vera","lola"]
}
out=Path("output");out.mkdir(exist_ok=True)
(out/"texte.txt").write_text(TEXT,encoding="utf-8")
reports=[]
for voice in GROUPS[sys.argv[1]]:
    path=out/("pocket_fr_"+voice+".wav")
    start=time.monotonic()
    try:
        subprocess.run(["pocket-tts","generate","--language","french_24l","--voice",voice,"--device","cpu","--text",TEXT,"--output-path",str(path)],check=True,timeout=240)
        audio,sr=sf.read(path)
        assert audio.size and np.isfinite(audio).all() and np.max(np.abs(audio))>0.0001
        reports.append(dict(voice=voice,status="generated",duration_seconds=len(audio)/sr,sample_rate=sr,elapsed_seconds=time.monotonic()-start,postprocessing=False,review="French accent and commercial voice provenance to verify"))
    except Exception as e:
        path.unlink(missing_ok=True)
        reports.append(dict(voice=voice,status="failed",error=str(e)))
    print(reports[-1],flush=True)
(out/"report.json").write_text(json.dumps(reports,indent=2,ensure_ascii=False),encoding="utf-8")
