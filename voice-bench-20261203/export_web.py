import os,sys,json,hashlib,time,inspect
from pathlib import Path
import numpy as np
import torch
import onnx
import onnxruntime as ort
from huggingface_hub import hf_hub_download
from tiny_voca import infer,export as ex
from tiny_voca import text as frontend
torch.set_num_threads(4)
family=sys.argv[1]
spec={"tiny5":("ymelka/tiny-voca-french","tiny-voca-french.pt","502ebbc0b9d442d056da1ef60926646394a2dbc8","2b6a78c4226211f6ac5c78d69f1aacfcb4f07bf6ad6b3508f501acc01450a0d4"),"tiny2":("DanielSuncost/tiny-voca-fr","tiny-voca-fr.pt","73f7700f514e70eef3b459aedcc49829d41945d4","61c00f50dffeda1cc8773243b4722a1d64b57a016db90ecd96477aae6225b3a9")}[family]
repo,name,rev,digest=spec
p=Path(hf_hub_download(repo,name,revision=rev))
with p.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==digest
if hasattr(infer,"match_frontend"):infer.match_frontend(p)
m=infer.load_model(p,device="cpu")
assert m.config.sample_rate==24000
v=m.vocoder
if family=="tiny2":
    freq=torch.linspace(0,24000/2,v.aperiodicity.shape[-1])
    with torch.no_grad():v.aperiodicity.copy_((((freq-1000)/500).clamp(0,1)*.65)[None,:].expand_as(v.aperiodicity))
else:
    # Modify only ONNX-compatible source-filter math. Original five-voice export has no mixture.
    import importlib
    source=Path(ex.__file__)
    s=source.read_text()
    old='''        return (filter_source(pulses, harmonic_real, harmonic_imaginary, "synth", c.synth_fft, c.synth_hop)
                + filter_source(noise, noise_real, noise_imaginary, "noise", c.noise_fft, c.noise_hop))'''
    new='''        frequency = torch.linspace(0, c.sample_rate / 2, c.synth_fft // 2 + 1, device=hidden.device)
        share = (((frequency - 1000.) / 500.).clamp(0., 1.) * .65)[None,None,:]
        keep = (1-share).sqrt()
        mixed = share.sqrt()
        harmonic = filter_source(pulses, harmonic_real*keep, harmonic_imaginary*keep, "synth", c.synth_fft, c.synth_hop)
        harmonic = harmonic + filter_source(noise.flip(1), harmonic_real*mixed, harmonic_imaginary*mixed, "synth", c.synth_fft, c.synth_hop)
        return harmonic + filter_source(noise, noise_real, noise_imaginary, "noise", c.noise_fft, c.noise_hop)'''
    assert s.count(old)==1
    source.write_text(s.replace(old,new))
    ex=importlib.reload(ex)
out=Path("output");out.mkdir(exist_ok=True)
model=out/(family+".onnx")
ex.export(m,model)
onnx.checker.check_model(str(model))
meta=ex.metadata(m,p)
meta["abl_profile"]="mixed65-v1"
meta["source_revision"]=rev
meta["checkpoint_sha256"]=digest
meta["sha256"]=hashlib.sha256(model.read_bytes()).hexdigest()
(out/(family+".json")).write_text(json.dumps(meta,ensure_ascii=False,indent=2))
# Preserve the actual text module and use a local eSpeak bridge in the browser.
(out/(family+"_frontend.py")).write_text(Path(frontend.__file__).read_text())
opts=ort.SessionOptions();opts.intra_op_num_threads=4
session=ort.InferenceSession(str(model),sess_options=opts,providers=["CPUExecutionProvider"])
reports=[]
for i,voice in enumerate(meta["voices"]):
    for sentence in ["Bonjour. Une histoire commence.","Enfin, la porte s'ouvrit et Gabriel sourit."]:
        phones=frontend.phonemize(sentence)
        t=time.monotonic()
        result=session.run(None,{"tokens":np.asarray([phones.ids],dtype=np.int64),"stress":np.asarray([phones.stress],dtype=np.int64),"voice":np.array([i],dtype=np.int64),"speed":np.array([1.],dtype=np.float32),"pitch_shift":np.array([0.],dtype=np.float32),"pitch_range":np.array([1.],dtype=np.float32)})
        a=result[0].reshape(-1)
        assert np.isfinite(a).all() and len(a)>2400 and len(a)<24000*35 and max(abs(a))>.0001
        reports.append({"voice":voice,"text":sentence,"seconds":len(a)/24000,"compute":time.monotonic()-t,"peak":float(max(abs(a)))})
(out/(family+"_report.json")).write_text(json.dumps(reports,ensure_ascii=False,indent=2))
print(json.dumps(reports,ensure_ascii=False),flush=True)
