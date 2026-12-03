import os,sys,json,time,subprocess
from pathlib import Path
import numpy as np
import soundfile as sf
text = "La pluie avait cessé peu avant minuit. Dans les ruelles désertes, les dernières lanternes éclairaient les pavés humides. Gabriel avançait lentement, une lettre serrée contre sa poitrine. Depuis vingt ans, il attendait ce moment.\n\nAu bout de la rue, une vieille maison semblait endormie. Il hésita, puis frappa trois coups à la porte.\n\n— Qui est là ? demanda une voix tremblante.\n\n— C'est moi, Gabriel. Je suis revenu.\n\nUn silence s'installa. La porte s'ouvrit enfin, et une femme apparut. Elle le regarda longtemps, incapable de prononcer un seul mot.\n\n— Tu es vivant ? murmura-t-elle.\n\nIl sourit. Il avait imaginé cette rencontre des centaines de fois, mais aucun discours ne lui semblait désormais nécessaire.\n\n— Pardonne-moi de t'avoir fait attendre.\n\nElle posa doucement sa main sur son épaule. Au loin, les cloches de la ville sonnèrent minuit. Pour la première fois depuis bien longtemps, Gabriel eut le sentiment d'être véritablement chez lui."
engine=sys.argv[1]
out=Path("output");out.mkdir(exist_ok=True)
path=out/(engine+".wav")
start=time.monotonic()
def supertonic():
    import sherpa_onnx as sh
    root=Path("sherpa-onnx-supertonic-3-tts-int8-2026-05-11")
    config=sh.OfflineTtsConfig(model=sh.OfflineTtsModelConfig(
        supertonic=sh.OfflineTtsSupertonicModelConfig(
            duration_predictor=str(root/"duration_predictor.int8.onnx"),
            text_encoder=str(root/"text_encoder.int8.onnx"),
            vector_estimator=str(root/"vector_estimator.int8.onnx"),
            vocoder=str(root/"vocoder.int8.onnx"),
            tts_json=str(root/"tts.json"),
            unicode_indexer=str(root/"unicode_indexer.bin"),
            voice_style=str(root/"voice.bin")),
        debug=False,num_threads=4,provider="cpu"))
    assert config.validate()
    return sh.OfflineTts(config)
def super_speak(model,txt,sid):
    import sherpa_onnx as sh
    c=sh.GenerationConfig()
    c.sid=sid
    c.speed=1.0
    c.num_steps=12
    c.extra={"lang":"fr"}
    a=model.generate(txt,c)
    return np.asarray(a.samples,dtype=np.float32),a.sample_rate
paragraphs=text.split("\n\n")
# Keep source punctuation. Groups may differ by backend for context length.
chunks=["\n\n".join(paragraphs[i:i+2]) for i in range(0,len(paragraphs),2)]
if engine.startswith("supertonic"):
    t=supertonic()
    sid={"supertonic_m1":5,"supertonic_m3":7}[engine]
    parts=[super_speak(t,p,sid) for p in chunks]
    sr=parts[0][1]
    audio=np.concatenate([a for a,r in parts])
    details={"voice":engine.split("_")[-1].upper(),"chunks":len(parts),"reference":None}
elif engine=="chatterbox_male":
    # Synthetic male preset only; never use a human voice or private manuscript.
    t=supertonic()
    ref,sr=super_speak(t,"Le matin se levait sur les collines. Il était temps de reprendre la route et de découvrir le monde qui nous attendait.",5)
    sf.write("synthetic_m1_prompt.wav",ref,sr)
    del t
    import torch
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    torch.set_num_threads(4)
    m=ChatterboxMultilingualTTS.from_pretrained(device="cpu",t3_model="v3")
    with torch.inference_mode():
        audio=torch.cat([m.generate(p,language_id="fr",audio_prompt_path="synthetic_m1_prompt.wav") for p in chunks],dim=-1).detach().cpu().numpy().reshape(-1)
    sr=m.sr
    details={"voice":"male conditioned on synthetic Supertonic M1","chunks":len(chunks),"reference":"synthetic M1, no human reference"}
elif engine=="voxcpm2_male":
    import torch
    from voxcpm import VoxCPM
    torch.set_num_threads(4)
    m=VoxCPM.from_pretrained("openbmb/VoxCPM2",load_denoiser=False,optimize=False,device="cpu")
    instruction="(Adult male native metropolitan French narrator, warm clear mid-low voice, natural restrained delivery)"
    with torch.inference_mode():
        audio=m.generate(text=instruction+text,seed=42)
    sr=m.tts_model.sample_rate
    details={"voice":"designed male French voice","chunks":1,"reference":None,"instruction":instruction}
else:raise ValueError(engine)
audio=np.asarray(audio).reshape(-1)
assert len(audio) and np.isfinite(audio).all() and np.max(np.abs(audio))>0.0001
sf.write(path,audio,sr,subtype="PCM_16")
elapsed=time.monotonic()-start
report=dict(engine=engine,duration_seconds=len(audio)/sr,sample_rate=sr,elapsed_seconds=elapsed,device="cpu",postprocessing=False,review="Listening and text fidelity required",**details)
(out/(engine+".json")).write_text(json.dumps(report,indent=2))
(out/"texte.txt").write_text(text,encoding="utf-8")
print(report,flush=True)
