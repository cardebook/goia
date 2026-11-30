#!/usr/bin/env python3
"""Optional adapter for a separately installed, licensed Stable Fast 3D CPU runtime.

Requires a PNG with transparency: no network access or model download is performed.
The model and third-party code are not bundled with Au Bon Livre Animation.
"""
import argparse
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, required=True)
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--image', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--texture-resolution', type=int, default=512, choices=(256, 512, 1024))
    args = parser.parse_args()
    os.environ.update(SF3D_USE_CPU='1', CUDA_VISIBLE_DEVICES='', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
    sys.path.insert(0, str(args.repo.resolve()))
    from PIL import Image
    import torch
    from sf3d.system import SF3D
    from sf3d.utils import resize_foreground

    image = Image.open(args.image).convert('RGBA')
    if image.getchannel('A').getextrema()[0] == 255:
        raise ValueError('SF3D : fournir un PNG détouré avec transparence pour le mode hors ligne')
    image = resize_foreground(image, 0.85)
    model = SF3D.from_pretrained(str(args.model.resolve()), config_name='config.yaml', weight_name='model.safetensors')
    model.to('cpu')
    model.eval()
    with torch.inference_mode():
        mesh, _ = model.run_image([image], bake_resolution=args.texture_resolution, remesh='none', vertex_count=-1)
    mesh.export(str(args.output), include_normals=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
