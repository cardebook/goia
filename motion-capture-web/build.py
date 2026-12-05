#!/usr/bin/env python3
"""Package the exact ABL model, local WASM runtime and web client."""
import hashlib, json, pathlib, shutil, subprocess, sys, tempfile
ROOT=pathlib.Path(__file__).resolve().parent
DIST=ROOT/"dist"
if DIST.exists():shutil.rmtree(DIST)
DIST.mkdir()
for name in ("index.html","style.css","app.mjs","avatar.mjs","core.mjs"):
    shutil.copy(ROOT/name,DIST/name)
with tempfile.TemporaryDirectory() as tmp:
    root=pathlib.Path(tmp)
    subprocess.run([sys.executable,str(ROOT/"plugin"/"restore_model.py"),"mediapipe",str(root/"models")],check=True)
    models=list((root/"models").rglob("face_landmarker.task"))
    assert len(models)==1
    (DIST/"models").mkdir()
    shutil.copy(models[0],DIST/"models"/"face_landmarker.task")
    for name in ("pose_landmarker_full.task","hand_landmarker.task"):
        found=list((root/"models").rglob(name));assert len(found)==1
        shutil.copy(found[0],DIST/"models"/name)
    assert hashlib.sha256((DIST/"models"/"pose_landmarker_full.task").read_bytes()).hexdigest()=="4eaa5eb7a98365221087693fcc286334cf0858e2eb6e15b506aa4a7ecdcec4ad"
    assert hashlib.sha256((DIST/"models"/"hand_landmarker.task").read_bytes()).hexdigest()=="fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"
    shutil.copy(root/"models"/"manifest.json",DIST/"models"/"ABL-manifest.json")
    for p in (root/"models").rglob("*"):
        if p.is_file() and any(k in p.name.upper() for k in ("LICENSE","NOTICE")):
            shutil.copy(p,DIST/"models"/p.name)
    subprocess.run(["npm","install","--prefix",str(root/"npm"),"--no-audit","--no-fund","--ignore-scripts","@mediapipe/tasks-vision@0.10.14","three@0.160.1"],check=True,timeout=180)
    pkg=root/"npm"/"node_modules"/"@mediapipe"/"tasks-vision"
    vendor=DIST/"vendor";vendor.mkdir()
    shutil.copy(pkg/"vision_bundle.mjs",vendor)
    shutil.copytree(pkg/"wasm",vendor/"wasm")
    for p in pkg.glob("LICENSE*"):shutil.copy(p,vendor)
    assert list((vendor/"wasm").glob("*.wasm"))
    three=root/"npm"/"node_modules"/"three"
    shutil.copy(three/"build"/"three.module.js",vendor/"three.module.mjs")
    shutil.copy(three/"LICENSE",vendor/"THREE-LICENSE.txt")
    shutil.copytree(ROOT/"3d",DIST/"3d")
    for p in (DIST/"3d").glob("*.mjs"):subprocess.run(["node","--check",str(p)],check=True)
    model=DIST/"models"/"face_landmarker.task"
    data={"model":"Exact Au Bon Livre Model Vault MediaPipe release","release":"abl-mediapipe-cpu-20261129","archive_sha256":"4f3aa0ef1f9855480300d9ae475280fc2f59aae74dc0288ef47d2cdf6ec4e309","face_model_sha256":hashlib.sha256(model.read_bytes()).hexdigest(),"face_model_bytes":model.stat().st_size,"runtime":"@mediapipe/tasks-vision 0.10.14 / CPU","avatar":"Original procedural 2.5D web rig, not reconstructed user geometry","privacy":"No remote media requests; all model and runtime files same-origin; camera images remain in browser"}
    (DIST/"provenance.json").write_text(json.dumps(data,indent=2))
    print("Verified local model and WASM:",json.dumps(data),flush=True)
for p in DIST.glob("*.mjs"):subprocess.run(["node","--check",str(p)],check=True)
subprocess.run(["node",str(ROOT/"test_core.mjs")],check=True)
subprocess.run(["node",str(ROOT/"3d"/"test.mjs")],check=True)
print("ABL motion-capture static package ready",flush=True)
