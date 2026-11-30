#!/usr/bin/env python3
"""Run local TripoSR with its DINO architecture config supplied offline."""
from pathlib import Path
import runpy
import sys

import huggingface_hub
import torch

dino_config = Path(sys.argv[1]).resolve(strict=True)
upstream = Path(sys.argv[2]).resolve(strict=True)
forwarded = sys.argv[3:]


def local_config_only(repo_id, filename, *args, **kwargs):
    if repo_id == "facebook/dino-vitb16" and filename == "config.json":
        return str(dino_config)
    raise RuntimeError(f"Téléchargement interdit pendant l'inférence locale : {repo_id}/{filename}")


huggingface_hub.hf_hub_download = local_config_only

# The verified official checkpoint is a PyTorch ZIP. Memory-map it instead of
# allocating a second full 1.7 GB copy while the CPU model is initialized.
original_torch_load = torch.load


def load_verified_checkpoint(path, *args, **kwargs):
    if isinstance(path, (str, Path)) and Path(path).name == "model.ckpt":
        kwargs.setdefault("mmap", True)
        kwargs.setdefault("weights_only", True)
    return original_torch_load(path, *args, **kwargs)


torch.load = load_verified_checkpoint
sys.path.insert(0, str(upstream.parent))
sys.argv = [str(upstream), *forwarded]
runpy.run_path(str(upstream), run_name="__main__")
