"""VideoForge CPU experiment: verified upstream weights, genuine text-to-video, no GPU."""
import json, pathlib, os, re, subprocess, time, sys, shutil, urllib.request
from cpu_studio import sha,verify,download,write_json
ROOT=pathlib.Path(os.environ["RUNNER_TEMP"])/"wan-test"
ROOT.mkdir(exist_ok=True)
CACHE=ROOT/"weights"
CACHE.mkdir(exist_ok=True)
OUT=pathlib.Path(os.environ["GITHUB_WORKSPACE"])/"videoforge-output"
OUT.mkdir(exist_ok=True)
ENGINE="f036d778c08c8dc7173adda072848cd89f22e47f"
MODELS=[
 ("off-grid-ai/Wan2.1-T2V-1.3B-GGUF","Wan2.1-T2V-1.3B-Q8_0.gguf"),
 ("off-grid-ai/Video-Companions-GGUF","umt5-xxl-encoder-Q4_K_M.gguf"),
 ("off-grid-ai/Video-Companions-GGUF","wan_2.1_vae.safetensors")]
PROMPT="Cinematic animated film, an adorable red fox with a white chest walks naturally from left to right along a woodland path, golden autumn leaves drift gently in the air, warm shafts of sunlight through tall trees, soft depth of field, detailed orange fur, stable low tracking camera, charming expressive character, smooth continuous motion, no text."
def info(url):
 with urllib.request.urlopen(url,timeout=60) as r:return json.load(r)
def weights():
 manifest=[]
 cached=CACHE/"manifest.json"
 if cached.is_file():
  entries=json.loads(cached.read_text())
  if [(x["repo"],x["file"]) for x in entries]!=MODELS: # list tuples below
   raise RuntimeError("Cache manifest does not match model family")
  for x in entries:
   p=CACHE/x["file"]
   verify(p,x["sha256"])
   if p.stat().st_size!=x["size"]:raise RuntimeError("Invalid cached size")
  write_json(OUT/"weights.json",entries)
  print("VERIFIED WEIGHT CACHE HIT",flush=True)
  return [CACHE/name for _,name in MODELS]

 for repo,name in MODELS:
  meta=info("https://huggingface.co/api/models/"+repo+"?blobs=true")
  rev=meta["sha"]
  if not re.fullmatch(r"[a-f0-9]{40}",rev):raise ValueError("Invalid HF revision")
  item=next(x for x in meta["siblings"] if x["rfilename"]==name)
  checksum=item["lfs"]["sha256"]
  size=item["lfs"]["size"]
  if not 0<size<5_000_000_000:raise ValueError("Unexpected checkpoint size")
  p=CACHE/name
  print("Download",repo,rev,name,size,checksum,flush=True)
  if p.exists():p.unlink()
  download("https://huggingface.co/"+repo+"/resolve/"+rev+"/"+name,p)
  verify(p,checksum)
  if p.stat().st_size!=size:raise ValueError("Unexpected file size")
  manifest.append({"repo":repo,"revision":rev,"file":name,"sha256":checksum,"size":size})
  write_json(OUT/"weights.json",manifest)
 write_json(cached,manifest)
 return [CACHE/name for _,name in MODELS]
def main():
 print("CPU resource snapshot",flush=True)
 subprocess.run(["free","-h"],check=True)
 subprocess.run(["df","-h",str(ROOT)],check=True)
 subprocess.run(["lscpu"],check=True)
 if not (CACHE/"manifest.json").exists() and shutil.disk_usage(ROOT).free<8_000_000_000:raise RuntimeError("Insufficient disk space")
 models=weights()
 if "--weights-only" in sys.argv:return
 request=json.loads((pathlib.Path(os.environ["GITHUB_WORKSPACE"])/"videoforge-cpu/request.json").read_text())
 prompt=request["prompt"]
 if not isinstance(prompt,str) or not 1<=len(prompt)<=500 or any(ord(x)<32 for x in prompt):raise ValueError("Invalid public prompt")
 if not re.fullmatch(r"[a-f0-9]{32}",request["id"]):raise ValueError("Invalid request ID")
 seed=request["seed"]
 if type(seed) is not int or not 0<=seed<=2147483647:raise ValueError("Invalid seed")
 b=pathlib.Path(os.environ["RUNNER_TEMP"])/"abl-sd"
 install=json.loads((b/"abl-install.json").read_text())
 assert install["commit"]==ENGINE
 exe=pathlib.Path(install["binary"])
 verify(exe,install["sha256"])
 h=subprocess.run([exe,"--help"],capture_output=True,text=True)
 helptext=h.stdout+h.stderr
 (OUT/"cli-help.txt").write_text(helptext)
 for flag in ["vid_gen","--diffusion-model","--t5xxl","--vae","--video-frames","--flow-shift","--fps"]:
  if flag not in helptext:raise RuntimeError("Expected CLI argument missing: "+flag)
 clip=OUT/"wan-preview.mp4"
 cmd=[exe,"-M","vid_gen","--diffusion-model",models[0],"--t5xxl",models[1],"--vae",models[2],"-p",prompt,"-n","blurry, distorted, watermark, text, frozen movement, extra limbs, flicker, low quality","-W","480","-H","272","--video-frames","17","--fps","16","--steps","24","--cfg-scale","6.0","--flow-shift","3.0","--sampling-method","euler","--backend","cpu","--vae-format","wan","--linear-scale","0.0078125","--attn-scale","0.0078125","--seed",str(seed),"-t",str(min(4,os.cpu_count() or 2)),"-o",clip,"-v"]
 cmd=list(map(str,cmd))
 write_json(OUT/"request.json",{"engine":ENGINE,"prompt":prompt,"job_id":request["id"],"command":cmd,"requested_frames":17,"requested_fps":16,"resolution":[480,272],"steps":24,"seed":seed,"device":"CPU","note":"Low-resolution experimental sample, no upscaling or frame interpolation."})
 env={**os.environ,"CUDA_VISIBLE_DEVICES":"","HIP_VISIBLE_DEVICES":"","SD_FFMPEG_PATH":shutil.which("ffmpeg") or "ffmpeg"}
 start=time.monotonic()
 print("REAL WAN GENERATION START",flush=True)
 subprocess.run(["/usr/bin/time","-v","-o",str(OUT/"resources.txt"),*cmd],check=True,env=env,timeout=4200)
 elapsed=time.monotonic()-start
 if not clip.is_file() or clip.stat().st_size<1000:raise RuntimeError("No generated video")
 probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-count_frames","-select_streams","v:0","-show_streams","-show_format","-of","json",str(clip)],text=True))
 video=probe["streams"][0]
 assert video["width"]==480 and video["height"]==272,video
 assert int(video["nb_read_frames"])==17,video
 # Validate decodability and distinct frames; this is not a subjective quality test.
 raw=subprocess.check_output(["ffmpeg","-v","error","-i",str(clip),"-an","-f","framemd5","-"])
 hashes=[x.split(b",")[-1].strip() for x in raw.splitlines() if not x.startswith(b"#") and x.strip()]
 assert len(hashes)==17 and len(set(hashes))>1,"No distinct generated frames"
 subprocess.run(["ffmpeg","-v","error","-y","-ss","0.5","-i",str(clip),"-frames:v","1",str(OUT/"preview.png")],check=True)
 # A changing but uniformly colored frame is not a successful visual result.
 import statistics
 frames=subprocess.check_output(["ffmpeg","-v","error","-i",str(clip),"-vf","scale=80:48","-an","-pix_fmt","rgb24","-f","rawvideo","-"])
 stride=80*48*3
 metrics=[]
 for i in range(0,len(frames),stride):
  f=frames[i:i+stride]
  if len(f)!=stride:continue
  r,g,b=f[::3],f[1::3],f[2::3]
  luma=[.2126*x+.7152*y+.0722*z for x,y,z in zip(r,g,b)]
  bins=len(set((x//16,y//16,z//16) for x,y,z in zip(r,g,b)))
  yellow=sum(x>150 and y>150 and z<100 for x,y,z in zip(r,g,b))/len(r)
  metrics.append({"luma_std":round(statistics.pstdev(luma),3),"color_bins":bins,"yellow_fraction":round(yellow,3)})
 gate=len(metrics)==17 and sum(x["luma_std"]>=8 and x["color_bins"]>=16 and x["yellow_fraction"]<.98 for x in metrics)>=14
 subprocess.run(["ffmpeg","-v","error","-y","-i",str(clip),"-vf","select='eq(n,0)+eq(n,4)+eq(n,8)+eq(n,12)+eq(n,16)',scale=240:136,tile=5x1","-frames:v","1",str(OUT/"contact-sheet.png")],check=True)
 write_json(OUT/"report.json",{"elapsed_seconds":round(elapsed,2),"distinct_frames":len(set(hashes)),"sha256":sha(clip),"probe":probe,"device":"CPU","nonuniformity_gate":gate,"frame_metrics":metrics,"quality_note":"Heuristic only; duck anatomy and gait need visual review."})
 if not gate:raise RuntimeError("Visual gate failed: near-uniform/degenerate frames, inspect artifact")
 print("REAL WAN GENERATION VALIDATED, NONUNIFORMITY GATE PASSED",elapsed,flush=True)
if __name__=="__main__":main()
