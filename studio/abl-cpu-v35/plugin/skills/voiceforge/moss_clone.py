#!/usr/bin/env python3
"""VoiceForge: local CPU reference-voice synthesis with MOSS-TTS-Nano."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import wave

HERE = Path(__file__).resolve().parent
VENDOR = HERE / "moss_cpu"
MODEL_HASHES = VENDOR / "MODELS.sha256.json"


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_models(root: Path, manifest: dict[str, str] | None = None) -> int:
    root = Path(root).expanduser().resolve(strict=True)
    manifest = manifest if manifest is not None else json.loads(MODEL_HASHES.read_text(encoding="utf-8"))
    for name, digest in manifest.items():
        path = (root / name).resolve()
        if not path.is_relative_to(root):
            raise ValueError("Chemin de modèle invalide")
        if not path.is_file():
            raise ValueError(f"Fichier de modèle manquant : {name}")
        if sha256(path) != digest:
            raise ValueError(f"SHA-256 incorrect : {name}")
    return len(manifest)


def audio_info(path: Path) -> dict:
    process = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
         "stream=codec_name,sample_rate,channels:format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, check=True, timeout=30,
    )
    result = json.loads(process.stdout)
    if not result.get("streams"):
        raise ValueError("Aucune piste audio lisible")
    stream = result["streams"][0]
    return {"seconds": float(result["format"]["duration"]),
            "sample_rate": int(stream["sample_rate"]), "channels": int(stream["channels"]),
            "codec": stream["codec_name"]}


def validate_request(reference: Path, text: str, output: Path, authorized: bool, note: str) -> dict:
    if not authorized or not note.strip():
        raise ValueError("Le consentement explicite et une note sont nécessaires pour la voix de référence")
    reference = Path(reference).expanduser().resolve(strict=True)
    output = Path(output).expanduser().resolve()
    if not reference.is_file():
        raise ValueError("La référence doit être un fichier audio")
    if not text.strip() or len(text) > 400:
        raise ValueError("Le texte doit contenir entre 1 et 400 caractères")
    if output.suffix.lower() != ".wav":
        raise ValueError("La sortie doit être un fichier WAV")
    if output.exists():
        raise FileExistsError(output)
    if output.with_suffix(output.suffix + ".clone.json").exists():
        raise FileExistsError(output.with_suffix(output.suffix + ".clone.json"))
    if not output.parent.is_dir():
        raise ValueError("Le dossier de sortie n'existe pas")
    info = audio_info(reference)
    if not 3.0 <= info["seconds"] <= 30.0:
        raise ValueError("Utiliser une référence entre 3 et 30 secondes")
    return info


def validate_output(path: Path) -> dict:
    with wave.open(str(path), "rb") as wav:
        rate, channels, width, frames = wav.getframerate(), wav.getnchannels(), wav.getsampwidth(), wav.getnframes()
        if rate != 48000 or channels != 2 or width != 2 or frames < rate // 4:
            raise ValueError("Format ou durée audio généré incorrect")
        nonzero = False
        while chunk := wav.readframes(65536):
            if any(chunk):
                nonzero = True
                break
        if not nonzero:
            raise ValueError("La génération audio est silencieuse")
    return {"sample_rate": rate, "channels": channels, "seconds": frames / rate, "sha256": sha256(path)}


def doctor(models: Path | None) -> dict:
    report = {"backend": "MOSS-TTS-Nano ONNX CPU", "python": sys.version.split()[0],
              "ffmpeg": bool(shutil.which("ffmpeg")), "ffprobe": bool(shutil.which("ffprobe")),
              "packages": {name: importlib.util.find_spec(name) is not None for name in ("numpy", "onnxruntime", "sentencepiece")}}
    if models is not None:
        try:
            report["verified_model_files"] = verify_models(models)
            report["models_ready"] = True
        except (OSError, ValueError) as exc:
            report["models_ready"] = False
            report["model_error"] = str(exc)
    report["ready"] = bool(report["ffmpeg"] and report["ffprobe"] and all(report["packages"].values()) and report.get("models_ready"))
    return report


def ensure_moss_models(root: Path, enabled: bool) -> None:
    names = json.loads(MODEL_HASHES.read_text(encoding="utf-8"))
    if enabled and any(not (Path(root) / name).is_file() for name in names):
        vault = HERE.parent / "model-vault" / "cpu_vault.py"
        subprocess.run([sys.executable, str(vault), "moss", str(root)], check=True, timeout=3600)


def synthesize(args: argparse.Namespace) -> dict:
    info = validate_request(args.reference, args.text, args.output, args.authorized, args.authorization_note)
    if not 1 <= args.threads <= 16:
        raise ValueError("Choisir entre 1 et 16 cœurs CPU")
    if not 50 <= args.max_frames <= 600:
        raise ValueError("Choisir entre 50 et 600 frames audio")
    model_root = args.models.expanduser().resolve()
    ensure_moss_models(model_root, not getattr(args, 'no_auto_restore', False))
    verify_models(model_root)
    output = args.output.expanduser().resolve()
    reference = args.reference.expanduser().resolve()
    if not shutil.which("ffmpeg"):
        raise ValueError("FFmpeg est nécessaire pour lire la référence")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    sys.path.insert(0, str(VENDOR))
    from onnx_tts_runtime import OnnxTtsRuntime

    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="moss-", dir=output.parent) as temp:
        tmp = Path(temp) / "result.wav"
        runtime = OnnxTtsRuntime(model_dir=model_root, thread_count=args.threads, max_new_frames=args.max_frames,
                                 sample_mode="fixed", execution_provider="cpu", output_dir=temp)
        result = runtime.synthesize(text=args.text, prompt_audio_path=reference, output_audio_path=tmp,
                                    sample_mode="fixed", do_sample=True, streaming=True,
                                    max_new_frames=args.max_frames, enable_wetext=False,
                                    enable_normalize_tts_text=True, seed=args.seed)
        audio = validate_output(tmp)
        chunks = result.get("chunk_results", [])
        truncated = any(len(item.get("generated_frames", [])) >= args.max_frames for item in chunks)
        with output.open("xb") as target, tmp.open("rb") as source:
            shutil.copyfileobj(source, target)
    report = {"backend": "MOSS-TTS-Nano ONNX CPU", "synthetic_voice": True,
              "reference_sha256": sha256(reference), "reference_audio": info,
              "authorization_note": args.authorization_note, "model_revisions": {
                  "tts": "1a901c370ea95b087bb36ed0b6e227c51c9801ef",
                  "codec": "ceff0d0749bfb3fa2d61149794ec6feef0d1e1ae"},
              "sample_mode": "fixed", "seed": args.seed, "threads": args.threads,
              "elapsed_seconds": round(time.monotonic() - start, 3), "audio": audio,
              "possibly_truncated": truncated}
    with output.with_suffix(output.suffix + ".clone.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("doctor", help="Vérifie les dépendances et les fichiers du modèle")
    check.add_argument("--models", type=Path)
    clone = commands.add_parser("synthesize", help="Produit une phrase depuis une référence autorisée")
    clone.add_argument("--models", type=Path, required=True)
    clone.add_argument("--reference", type=Path, required=True)
    clone.add_argument("--text", required=True)
    clone.add_argument("--output", type=Path, required=True)
    clone.add_argument("--authorized", action="store_true", help="Confirme l'autorisation de la personne concernée")
    clone.add_argument("--authorization-note", default="", help="Précise l'autorisation ou la référence synthétique")
    clone.add_argument("--threads", type=int, default=4)
    clone.add_argument("--seed", type=int, default=42)
    clone.add_argument("--max-frames", type=int, default=375)
    clone.add_argument("--no-auto-restore", action="store_true", help="Désactive le téléchargement des modèles manquants")
    args = parser.parse_args()
    try:
        report = doctor(args.models) if args.command == "doctor" else synthesize(args)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if args.command != "doctor" or report["ready"] else 1
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, ImportError) as exc:
        print(f"VoiceForge MOSS : {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
