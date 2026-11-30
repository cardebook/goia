#!/usr/bin/env python3
"""Validated single-image TripoSR reconstruction, CPU and offline."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
EXPECTED = "429e2c6b22a0923967459de24d67f05962b235f79cde6b032aa7ed2ffcd970ee"


def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_inputs(image, repo, weights, output, resolution):
    image, repo, weights, output = [Path(p).expanduser().resolve() for p in (image, repo, weights, output)]
    for path in (image, repo / "run.py", weights / "config.yaml", weights / "model.ckpt", HERE / "dino_vitb16_config.json"):
        if not path.is_file():
            raise FileNotFoundError(path)
    if output.exists() or output.with_suffix(output.suffix + ".json").exists():
        raise FileExistsError(output)
    if output.suffix.lower() != ".glb" or not output.parent.is_dir():
        raise ValueError("La sortie doit être un nouveau fichier GLB dans un dossier existant")
    if not 64 <= resolution <= 128:
        raise ValueError("Résolution CPU : de 64 à 128")
    if sha256(weights / "model.ckpt") != EXPECTED:
        raise ValueError("SHA-256 des poids TripoSR incorrect")
    return image, repo, weights, output


def check_glb(path):
    data = Path(path).read_bytes()
    if len(data) < 28:
        raise ValueError("GLB incomplet")
    magic, version, total, json_len, json_type = struct.unpack_from("<4sIIII", data)
    if magic != b"glTF" or version != 2 or total != len(data) or json_type != 0x4E4F534A or json_len > len(data) - 20:
        raise ValueError("En-tête GLB invalide")
    doc = json.loads(data[20:20 + json_len].decode("utf-8").rstrip(" \x00"))
    if not doc.get("meshes"):
        raise ValueError("GLB sans maillage")
    for obj in doc.get("buffers", []) + doc.get("images", []):
        if obj.get("uri") and not obj["uri"].startswith("data:"):
            raise ValueError("GLB dépend d'un fichier externe")
    return {"meshes": len(doc["meshes"]), "sha256": sha256(path)}


def reconstruct(args):
    image, repo, weights, output = check_inputs(args.image, args.repo, args.weights, args.output, args.resolution)
    if not 1 <= args.threads <= 8:
        raise ValueError("Choisir de 1 à 8 threads")
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="abl-tripo-", dir=output.parent) as tmp:
        work = Path(tmp)
        (work / "0").mkdir()
        env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", CUDA_VISIBLE_DEVICES="",
                   OMP_NUM_THREADS=str(args.threads), MKL_NUM_THREADS=str(args.threads))
        cmd = [sys.executable, str(HERE / "triposr_entry.py"), str(HERE / "dino_vitb16_config.json"), str(repo / "run.py"),
               str(image), "--device", "cpu", "--pretrained-model-name-or-path", str(weights), "--no-remove-bg",
               "--chunk-size", "2048", "--mc-resolution", str(args.resolution), "--model-save-format", "glb", "--output-dir", str(work)]
        subprocess.run(cmd, check=True, timeout=args.timeout, env=env, cwd=repo)
        mesh = work / "0" / "mesh.glb"
        check_glb(mesh)
        if args.orientation == "gltf":
            # Upstream local TripoSR emits Z-up geometry. Rotate it to glTF's
            # Y-up convention so Blender imports the tested model upright.
            import numpy as np
            import trimesh
            scene = trimesh.load(mesh, force="scene", process=False)
            scene.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0]))
            mesh = work / "oriented.glb"
            scene.export(mesh)
        info = check_glb(mesh)
        with output.open("xb") as target, mesh.open("rb") as source:
            shutil.copyfileobj(source, target)
    report = {"method": "TripoSR officiel local CPU", "source_image_sha256": sha256(image),
              "model_sha256": EXPECTED, "model_license": "MIT", "mesh": info,
              "resolution": args.resolution, "threads": args.threads,
              "orientation": args.orientation,
              "seconds": round(time.monotonic() - start, 2), "rigged": False, "animated": False}
    with output.with_suffix(output.suffix + ".json").open("x", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=False, indent=2)
        file.write("\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--image", type=Path, required=True, help="Image locale sur fond gris, sujet centré")
    p.add_argument("--repo", type=Path, required=True, help="Dossier du code TripoSR dans le studio V13")
    p.add_argument("--weights", type=Path, required=True, help="Dossier contenant config.yaml et model.ckpt")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--resolution", type=int, default=64)
    p.add_argument("--threads", type=int, default=2)
    p.add_argument("--orientation", choices=("gltf", "raw"), default="gltf")
    p.add_argument("--timeout", type=int, default=900)
    args = p.parse_args()
    try:
        reconstruct(args)
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"TripoSR CPU : {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
