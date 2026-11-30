#!/usr/bin/env python3
"""TripoSR CPU reconstruction with an embedded UV texture using software EGL."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ANIMATION = HERE.parent / 'animation-studio'
sys.path.insert(0, str(ANIMATION))
from triposr_cpu import EXPECTED, check_glb, check_inputs, sha256


def run(args):
    import numpy as np
    from PIL import Image
    import trimesh

    image, repo, weights, output = check_inputs(args.image, args.repo, args.weights, args.output, args.resolution)
    if not 1 <= args.threads <= 8 or args.texture_resolution not in (256, 512, 1024):
        raise ValueError('Paramètres CPU ou texture hors limites')
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix='abl-triposr-uv-', dir=output.parent) as tmp:
        work = Path(tmp)
        (work / '0').mkdir()
        cmd = [sys.executable, str(HERE / 'triposr_egl_entry.py'), str(ANIMATION / 'dino_vitb16_config.json'),
               str(repo / 'run.py'), str(image), '--device', 'cpu', '--pretrained-model-name-or-path', str(weights),
               '--no-remove-bg', '--chunk-size', '2048', '--mc-resolution', str(args.resolution),
               '--model-save-format', 'obj', '--bake-texture', '--texture-resolution', str(args.texture_resolution),
               '--output-dir', str(work)]
        env = {**os.environ, 'HF_HUB_OFFLINE': '1', 'TRANSFORMERS_OFFLINE': '1', 'CUDA_VISIBLE_DEVICES': '',
               'LIBGL_ALWAYS_SOFTWARE': '1', 'OMP_NUM_THREADS': str(args.threads), 'MKL_NUM_THREADS': str(args.threads)}
        subprocess.run(cmd, cwd=repo, env=env, check=True, timeout=args.timeout)
        obj, texture = work / '0' / 'mesh.obj', work / '0' / 'texture.png'
        if not obj.is_file() or not texture.is_file():
            raise ValueError('Maillage ou texture TripoSR absent')
        with Image.open(texture) as im:
            if im.format != 'PNG' or im.size != (args.texture_resolution, args.texture_resolution):
                raise ValueError('Texture TripoSR invalide')
            color_image = im.convert('RGB')
        mesh = trimesh.load(obj, force='mesh', process=False)
        uv = getattr(mesh.visual, 'uv', None)
        if uv is None or len(uv) != len(mesh.vertices) or not len(mesh.faces):
            raise ValueError('UV ou géométrie manquants')
        material = trimesh.visual.material.PBRMaterial(baseColorTexture=color_image,
                    baseColorFactor=[255,255,255,255], metallicFactor=0, roughnessFactor=.8)
        mesh.visual = trimesh.visual.TextureVisuals(uv=uv.copy(), material=material)
        scene = mesh.scene()
        scene.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0]))
        result = work / 'textured.glb'
        scene.export(result)
        check_glb(result)
        with output.open('xb') as target, result.open('rb') as source:
            shutil.copyfileobj(source, target)
        texture_hash = sha256(texture)
    report = {'method': 'TripoSR CPU, texture UV xatlas + EGL logiciel', 'model_sha256': EXPECTED,
              'image_sha256': sha256(image), 'glb_sha256': sha256(output), 'texture_sha256': texture_hash,
              'resolution': args.resolution, 'texture_resolution': args.texture_resolution,
              'seconds': round(time.monotonic() - started, 2), 'device': 'CPU', 'rigged': False, 'animated': False}
    with output.with_suffix(output.suffix + '.json').open('x', encoding='utf-8') as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('image', 'repo', 'weights', 'output'):
        parser.add_argument('--' + flag, type=Path, required=True)
    parser.add_argument('--resolution', type=int, default=96)
    parser.add_argument('--texture-resolution', type=int, default=512)
    parser.add_argument('--threads', type=int, default=2)
    parser.add_argument('--timeout', type=int, default=3600)
    try:
        run(parser.parse_args())
        return 0
    except Exception as exc:
        print('TripoSR UV CPU :', exc, file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
