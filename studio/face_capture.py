"""MediaPipe video to FacialForge 3D timeline (local CPU, no media uploads)."""
import argparse, json, math
from pathlib import Path
import cv2
import mediapipe as mp
import numpy as np

def capture(video, model, output):
    if output.exists():
        raise FileExistsError(output)
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS)
    if not cap.isOpened() or not math.isfinite(fps) or fps <= 0:
        cap.release()
        raise ValueError("Invalid input video")
    options = mp.tasks.vision.FaceLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(model)),
        running_mode=mp.tasks.vision.RunningMode.VIDEO,
        num_faces=1, output_face_blendshapes=True)
    records = []
    last_ms = -1
    try:
        with mp.tasks.vision.FaceLandmarker.create_from_options(options) as detector:
            while True:
                ok, frame = cap.read()
                if not ok: break
                t = len(records)/fps
                ms = max(last_ms+1, round(t*1000)); last_ms=ms
                rgb = cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)
                result = detector.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,data=rgb),ms)
                records.append({c.category_name:float(c.score) for c in result.face_blendshapes[0]} if result.face_blendshapes else None)
    finally:
        cap.release()
    valid = [i for i,r in enumerate(records) if r]
    if len(records)<2 or len(valid)<2 or len(valid)/len(records)<0.9:
        raise ValueError("Insufficient tracked frames; inspect the source")
    if any((b-a)/fps>0.25 for a,b in zip(valid,valid[1:])) or valid[0]/fps>0.25 or (len(records)-1-valid[-1])/fps>0.25:
        raise ValueError("Tracking gap exceeds 250ms")
    names=sorted(set.intersection(*(set(records[i]) for i in valid))-{'_neutral'})
    if not names: raise ValueError("No compatible coefficients")
    times=np.arange(len(records))/fps
    seconds=len(records)/fps
    channels={}
    for name in names:
        values=np.interp(np.arange(len(records)),valid,[records[i][name] for i in valid])
        if not np.isfinite(values).all(): raise ValueError("Nonfinite coefficient")
        channels[name]=[[float(t),float(np.clip(v,0,1))] for t,v in zip(times,values)]+[[seconds,float(np.clip(values[-1],0,1))]]
    with output.open('x') as f: json.dump({'seconds':seconds,'channels':channels},f)
    print(f'{len(valid)}/{len(records)} tracked frames, {len(names)} expression channels')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('video',type=Path);p.add_argument('model',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();capture(a.video,a.model,a.output)
