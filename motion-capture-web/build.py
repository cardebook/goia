#!/usr/bin/env python3
"""Package the exact ABL model, local WASM runtime and web client."""
import hashlib, json, pathlib, shutil, subprocess, sys, tempfile, urllib.request, struct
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
    subprocess.run(["npm","install","--prefix",str(root/"npm"),"--no-audit","--no-fund","--ignore-scripts","@mediapipe/tasks-vision@0.10.14","three@0.160.1","delaunator@5.0.1"],check=True,timeout=180)
    pkg=root/"npm"/"node_modules"/"@mediapipe"/"tasks-vision"
    vendor=DIST/"vendor";vendor.mkdir()
    shutil.copy(pkg/"vision_bundle.mjs",vendor)
    shutil.copytree(pkg/"wasm",vendor/"wasm")
    for p in pkg.glob("LICENSE*"):shutil.copy(p,vendor)
    assert list((vendor/"wasm").glob("*.wasm"))
    three=root/"npm"/"node_modules"/"three"
    shutil.copy(three/"build"/"three.module.js",vendor/"three.module.mjs")
    shutil.copy(three/"LICENSE",vendor/"THREE-LICENSE.txt")
    dela=root/"npm"/"node_modules"/"delaunator"
    shutil.copy(dela/"delaunator.min.js",vendor/"delaunator.js")
    shutil.copy(dela/"LICENSE",vendor/"DELAUNATOR-LICENSE.txt")
    (vendor/"loaders").mkdir()
    shutil.copy(three/"examples"/"jsm"/"loaders"/"GLTFLoader.js",vendor/"loaders"/"GLTFLoader.js")
    shutil.copytree(three/"examples"/"jsm"/"utils",vendor/"utils")
    # Existing MIT-licensed Rocketbox human, byte-pinned converted GLB, no third-party runtime.
    avatars=DIST/"avatars";avatars.mkdir()
    origin="https://raw.githubusercontent.com/927tanmay/react-ai-voice-avatar/fc1398c2f8ba600c3676a5277684ed4f3e2731d7/assets/avatars/"
    def get(url):
        with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"ABL-Avatar/1.0"}),timeout=90) as r:return r.read()
    raw=get(origin+"aarav.glb")
    assert len(raw)==4673948
    assert hashlib.sha1(("blob "+str(len(raw))+"\0").encode()+raw).hexdigest()=="e5d6c4c3319e0e45f7715b05605f695295849654"
    assert raw[:4]==b"glTF"
    size,kind=struct.unpack_from("<II",raw,12);assert kind==0x4e4f534a
    g=json.loads(raw[20:20+size])
    names={x.get("name","") for x in g["nodes"]}
    morphs={n for mesh in g["meshes"] for n in mesh.get("extras",{}).get("targetNames",[])}
    canon=set("browDownLeft browDownRight browInnerUp browOuterUpLeft browOuterUpRight cheekPuff cheekSquintLeft cheekSquintRight eyeBlinkLeft eyeBlinkRight eyeLookDownLeft eyeLookDownRight eyeLookInLeft eyeLookInRight eyeLookOutLeft eyeLookOutRight eyeLookUpLeft eyeLookUpRight eyeSquintLeft eyeSquintRight eyeWideLeft eyeWideRight jawForward jawLeft jawOpen jawRight mouthClose mouthDimpleLeft mouthDimpleRight mouthFrownLeft mouthFrownRight mouthFunnel mouthLeft mouthLowerDownLeft mouthLowerDownRight mouthPressLeft mouthPressRight mouthPucker mouthRight mouthRollLower mouthRollUpper mouthShrugLower mouthShrugUpper mouthSmileLeft mouthSmileRight mouthStretchLeft mouthStretchRight mouthUpperUpLeft mouthUpperUpRight noseSneerLeft noseSneerRight tongueOut".split())
    required={"Head","Neck","Hips","Spine"}|{side+part for side in ("Left","Right") for part in ("Arm","ForeArm","Hand","UpLeg","Leg","Foot")}|{side+"Hand"+finger+str(i) for side in ("Left","Right") for finger in ("Thumb","Index","Middle","Ring","Pinky") for i in (1,2,3)}
    assert required<=names,sorted(required-names)
    assert len(canon&morphs)>=50 and {"jawOpen","eyeBlinkLeft","eyeBlinkRight","mouthPucker","mouthSmileLeft","mouthSmileRight"}<=morphs
    assert g.get("skins") and g.get("images") and all("uri" not in b for b in g["buffers"])
    assert not g.get("extensionsRequired"),g.get("extensionsRequired")
    (avatars/"aarav.glb").write_bytes(raw)
    (avatars/"SOURCE.md").write_bytes(get(origin+"LICENSE.md"))
    lic=get("https://raw.githubusercontent.com/microsoft/Microsoft-Rocketbox/master/LICENSE.md")
    assert b"MIT License" in lic and b"Microsoft" in lic
    (avatars/"LICENSE-Microsoft-Rocketbox.txt").write_bytes(lic)
    report={"source":"Microsoft Rocketbox Male_Adult_04, converted by 927tanmay/react-ai-voice-avatar","license":"MIT; preserve copyright notice","revision":"fc1398c2f8ba600c3676a5277684ed4f3e2731d7","sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw),"nodes":len(g["nodes"]),"skins":len(g["skins"]),"images":len(g["images"]),"arkit_names":sorted(canon&morphs),"missing_arkit":sorted(canon-morphs),"required_bones":sorted(required)}
    (avatars/"manifest.json").write_text(json.dumps(report,indent=2))
    print("Rocketbox avatar verified:",json.dumps(report),flush=True)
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
