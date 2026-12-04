"""VideoForge CPU experiment: verified upstream weights, genuine text-to-video, no GPU."""
import json, pathlib, os, re, subprocess, time, sys, shutil, urllib.request
from cpu_studio import sha,verify,download,write_json
ROOT=pathlib.Path(os.environ["RUNNER_TEMP"])/"wan-test"
ROOT.mkdir(exist_ok=True)
OUT=pathlib.Path(os.environ["GITHUB_WORKSPACE"])/"videoforge-output"
OUT.mkdir(exist_ok=True)
ENGINE="f036d778c08c8dc7173adda072848cd89f22e47f"
MODELS=[
 ("off-grid-ai/Wan2.1-T2V-1.3B-GGUF","Wan2.1-T2V-1.3B-Q4_K_S.gguf"),
 ("off-grid-ai/Video-Companions-GGUF","umt5-xxl-encoder-Q4_K_M.gguf"),
 ("off-grid-ai/Video-Companions-GGUF","wan_2.1_vae.safetensors")]
PROMPT="Cinematic animated film, an adorable red fox with a white chest walks naturally from left to right along a woodland path, golden autumn leaves drift gently in the air, warm shafts of sunlight through tall trees, soft depth of field, detailed orange fur, stable low tracking camera, charming expressive character, smooth continuous motion, no text."
def info(url):
 with urllib.request.urlopen(url,timeout=60) as r:return json.load(r)
def weights():
 manifest=[]
 for repo,name in MODELS:
  meta=info("https://huggingface.co/api/models/"+repo+"?blobs=true")
  rev=meta["sha"]
  if not re.fullmatch(r"[a-f0-9]{40}",rev):raise ValueError("Invalid HF revision")
  item=next(x for x in meta["siblings"] if x["rfilename"]==name)
  checksum=item["lfs"]["sha256"]
  size=item["lfs"]["size"]
  if not 0<size<5_000_000_000:raise ValueError("Unexpected checkpoint size")
  p=ROOT/name
  print("Download",repo,rev,name,size,checksum,flush=True)
  download("https://huggingface.co/"+repo+"/resolve/"+rev+"/"+name,p)
  verify(p,checksum)
  if p.stat().st_size!=size:raise ValueError("Unexpected file size")
  manifest.append({"repo":repo,"revision":rev,"file":name,"sha256":checksum,"size":size})
  write_json(OUT/"weights.json",manifest)
 return [ROOT/name for _,name in MODELS]
def main():
 print("CPU resource snapshot",flush=True)
 subprocess.run(["free","-h"],check=True)
 subprocess.run(["df","-h",str(ROOT)],check=True)
 subprocess.run(["lscpu"],check=True)
 if shutil.disk_usage(ROOT).free<8_000_000_000:raise RuntimeError("Insufficient disk space")
 models=weights()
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
 cmd=[exe,"-M","vid_gen","--diffusion-model",models[0],"--t5xxl",models[1],"--vae",models[2],"-p",PROMPT,"-n","blurry, distorted, watermark, text, frozen movement, extra limbs, flicker, low quality","-W","320","-H","192","--video-frames","33","--fps","16","--steps","12","--cfg-scale","6.0","--flow-shift","3.0","--sampling-method","euler","--seed","42","-t",str(min(4,os.cpu_count() or 2)),"-o",clip,"-v"]
 cmd=list(map(str,cmd))
 write_json(OUT/"request.json",{"engine":ENGINE,"prompt":PROMPT,"command":cmd,"requested_frames":33,"requested_fps":16,"resolution":[320,192],"steps":12,"seed":42,"device":"CPU","note":"Low-resolution experimental sample, no upscaling or frame interpolation."})
 env={**os.environ,"CUDA_VISIBLE_DEVICES":"","HIP_VISIBLE_DEVICES":"","SD_FFMPEG_PATH":shutil.which("ffmpeg") or "ffmpeg"}
 start=time.monotonic()
 print("REAL WAN GENERATION START",flush=True)
 subprocess.run(["/usr/bin/time","-v","-o",str(OUT/"resources.txt"),*cmd],check=True,env=env,timeout=3200)
 elapsed=time.monotonic()-start
 if not clip.is_file() or clip.stat().st_size<1000:raise RuntimeError("No generated video")
 probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-count_frames","-select_streams","v:0","-show_streams","-show_format","-of","json",str(clip)],text=True))
 video=probe["streams"][0]
 assert video["width"]==320 and video["height"]==192,video
 assert int(video["nb_read_frames"])==33,video
 # Validate decodability and distinct frames; this is not a subjective quality test.
 raw=subprocess.check_output(["ffmpeg","-v","error","-i",str(clip),"-an","-f","framemd5","-"])
 hashes=[x.split(b",")[-1].strip() for x in raw.splitlines() if not x.startswith(b"#") and x.strip()]
 assert len(hashes)==33 and len(set(hashes))>1,"No distinct generated frames"
 subprocess.run(["ffmpeg","-v","error","-y","-ss","1","-i",str(clip),"-frames:v","1",str(OUT/"preview.png")],check=True)
 write_json(OUT/"report.json",{"elapsed_seconds":round(elapsed,2),"distinct_frames":len(set(hashes)),"sha256":sha(clip),"probe":probe,"device":"CPU"})
 print("REAL WAN GENERATION VALIDATED",elapsed,flush=True)
if __name__=="__main__":main()
