#!/usr/bin/env python3
"""Bounded 3D production director; Blender performs the actual geometry work."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def save(path, data):
    path = Path(path)
    temp = path.with_name(path.name + '.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(path)


def resolve_input(root, relative):
    if not isinstance(relative, str) or not relative or '\0' in relative:
        raise ValueError('Nom de fichier invalide')
    base = Path(root).resolve(strict=True)
    path = Path(relative)
    if path.is_absolute():
        raise ValueError('Le chemin doit être relatif au dossier des entrées')
    candidate = (base / path).resolve()
    if not candidate.is_relative_to(base):
        raise ValueError('Chemin hors du dossier des entrées')
    if not candidate.is_file():
        raise FileNotFoundError('Fichier d’entrée absent')
    if candidate.stat().st_size > 250_000_000:
        raise ValueError('Fichier d’entrée trop volumineux')
    return candidate


def validate_task(task):
    if not isinstance(task, dict):
        raise ValueError('Tâche invalide')
    kind = task.get('kind')
    if kind == 'environment':
        if set(task) != {'kind', 'request'}:
            raise ValueError('Paramètres de décor invalides')
        return {'kind': kind, 'request': task['request'], 'plan': plan_environment(task['request'])}
    if kind == 'mesh_cleanup':
        if not {'kind', 'source'} <= set(task) or set(task) - {'kind', 'source', 'ratio', 'smooth_shading', 'smooth_iterations'}:
            raise ValueError('Paramètres de nettoyage invalides')
        ratio = task.get('ratio', 1.0)
        if isinstance(ratio, bool) or not isinstance(ratio, (float, int)) or not 0.2 <= ratio <= 1:
            raise ValueError('Ratio de simplification hors limites')
        if not isinstance(task['source'], str) or Path(task['source']).suffix.lower() != '.glb':
            raise ValueError('Un fichier GLB est nécessaire')
        shading = task.get('smooth_shading', False)
        iterations = task.get('smooth_iterations', 0)
        if type(shading) is not bool or type(iterations) is not int or not 0 <= iterations <= 2:
            raise ValueError('Paramètres de lissage hors limites')
        return {'kind': kind, 'source': task['source'], 'ratio': float(ratio),
                'smooth_shading': shading, 'smooth_iterations': iterations}
    if kind == 'image_to_3d':
        if not {'kind','source','backend'} <= set(task) or set(task) - {'kind','source','backend','texture'} or task['backend'] not in ('triposr', 'sf3d'):
            raise ValueError('Moteur 3D ou paramètres non pris en charge')
        if not isinstance(task['source'], str) or Path(task['source']).suffix.lower() not in ('.png', '.jpg', '.jpeg'):
            raise ValueError('Une image PNG ou JPEG est nécessaire')
        if type(task.get('texture', False)) is not bool or ('texture' in task and task['backend'] != 'triposr'):
            raise ValueError('Option de texture invalide')
        return dict(task)
    raise ValueError('Type de tâche 3D non pris en charge')


def validate_backend(task, config):
    if task['backend'] == 'sf3d' and config.get('sf3d_license_accepted') is not True:
        raise ValueError('La licence Stable Fast 3D doit être acceptée avant utilisation')
    keys = ('sf3d_python', 'sf3d_repo', 'sf3d_model_dir', 'sf3d_model_sha256') if task['backend'] == 'sf3d' else ('triposr_python', 'triposr_repo', 'triposr_weights', 'skills_root')
    if any(not config.get(k) for k in keys):
        raise ValueError('Configuration du moteur incomplète : ' + ', '.join(keys))


def ensure_triposr_runtime(config):
    root = config.get('triposr_runtime_root')
    python = Path(config['triposr_python'])
    repo = Path(config['triposr_repo'])
    if root and config.get('auto_restore_cpu', True) and (not python.is_file() or not (repo / 'run.py').is_file()):
        vault = Path(config['skills_root']) / 'model-vault' / 'cpu_vault.py'
        subprocess.run([sys.executable, str(vault), 'setup-triposr', str(root)], check=True, timeout=3600)
        config['triposr_python'] = str(Path(root) / 'venv' / 'bin' / 'python')
        config['triposr_repo'] = str(Path(root) / 'source' / 'TripoSR')


def ensure_blender(config):
    root = config.get('blender_runtime_root')
    binary = Path(config.get('blender') or shutil.which('blender') or '')
    if root and config.get('auto_restore_cpu', True) and not binary.is_file():
        vault = Path(config['skills_root']) / 'model-vault' / 'cpu_vault.py'
        subprocess.run([sys.executable, str(vault), 'setup-blender', str(root)], check=True, timeout=3600)
        config['blender'] = str(Path(root) / 'blender')


def ensure_triposr_weights(config):
    weights = Path(config['triposr_weights'])
    if config.get('auto_restore_cpu', True) and not all((weights / p).is_file() for p in ('model.ckpt', 'config.yaml')):
        vault = Path(config['skills_root']) / 'model-vault' / 'cpu_vault.py'
        subprocess.run([sys.executable, str(vault), 'triposr', str(weights)], check=True, timeout=3600)


def generate_cpu(spec, config, root, image):
    validate_backend(spec, config)
    raw = root / 'source.glb'
    backend = spec['backend']
    if backend == 'triposr':
        ensure_triposr_runtime(config)
        ensure_triposr_weights(config)
        script = HERE / 'triposr_uv_cpu.py' if spec.get('texture', False) else Path(config['skills_root']) / 'animation-studio' / 'triposr_cpu.py'
        command = [config['triposr_python'], str(script), '--image', str(image), '--repo', config['triposr_repo'],
                   '--weights', config['triposr_weights'], '--output', str(raw), '--resolution', str(config.get('triposr_resolution', 96)),
                   '--threads', '2', '--timeout', '3600']
        if spec.get('texture', False):
            command.extend(['--texture-resolution', str(config.get('triposr_texture_resolution', 512))])
    else:
        model = Path(config['sf3d_model_dir']).resolve()
        weights = model / 'model.safetensors'
        expected = config['sf3d_model_sha256'].lower()
        if not re.fullmatch(r'[0-9a-f]{64}', expected) or not weights.is_file() or digest(weights) != expected:
            raise ValueError('Poids SF3D absents ou empreinte SHA-256 incorrecte')
        if not (model / 'config.yaml').is_file() or not (Path(config['sf3d_repo']) / 'sf3d/system.py').is_file():
            raise ValueError('Code ou configuration SF3D absent')
        command = [config['sf3d_python'], str(HERE / 'sf3d_cpu.py'), '--repo', config['sf3d_repo'],
                   '--model', str(model), '--image', str(image), '--output', str(raw)]
    env = {**os.environ, 'CUDA_VISIBLE_DEVICES': '', 'SF3D_USE_CPU': '1', 'HF_HUB_OFFLINE': '1',
           'TRANSFORMERS_OFFLINE': '1', 'OMP_NUM_THREADS': '2', 'MKL_NUM_THREADS': '2', 'LIBGL_ALWAYS_SOFTWARE': '1'}
    with (root / 'generation.log').open('wb') as log:
        result = subprocess.run([str(x) for x in command], cwd=root, env=env, stdout=log,
                                stderr=subprocess.STDOUT, timeout=3600, check=False)
    if result.returncode:
        raise RuntimeError('Génération ' + backend + ' impossible : consulter generation.log')
    info = check_glb(raw)
    if (backend == 'sf3d' or spec.get('texture', False)) and not info['images']:
        raise ValueError('Le moteur a produit un GLB sans la texture demandée')
    return raw


def check_glb(path):
    data = Path(path).read_bytes()
    if len(data) < 28:
        raise ValueError('GLB incomplet')
    magic, version, length, json_length, chunk = struct.unpack_from('<4sIIII', data)
    if magic != b'glTF' or version != 2 or length != len(data) or chunk != 0x4E4F534A or json_length > len(data) - 20:
        raise ValueError('GLB invalide')
    doc = json.loads(data[20:20+json_length].decode('utf-8').rstrip(' \x00'))
    if not doc.get('meshes'):
        raise ValueError('Le GLB ne contient pas de maillage')
    if any(x.get('uri') and not x['uri'].startswith('data:') for x in doc.get('buffers', []) + doc.get('images', [])):
        raise ValueError('Le GLB dépend de fichiers externes')
    return {'meshes': len(doc['meshes']), 'materials': len(doc.get('materials', [])), 'images': len(doc.get('images', []))}


def execute(task, config, output):
    spec = validate_task(task)
    root = Path(output).resolve()
    root.mkdir(parents=True, exist_ok=False)
    start = time.monotonic()
    events = []
    try:
        save(root / 'status.json', {'state': 'RUNNING', 'stage': 'planning', 'events': events})
        ensure_blender(config)
        source = None
        if spec['kind'] in ('mesh_cleanup', 'image_to_3d'):
            original = resolve_input(config['inputs_root'], spec['source'])
            source = root / ('source.glb' if spec['kind'] == 'mesh_cleanup' else 'source_image' + original.suffix.lower())
            expected = digest(original)
            shutil.copyfile(original, source)
            if digest(source) != expected:
                raise ValueError('L’entrée a changé pendant sa copie')
            spec['input_sha256'] = expected
            if spec['kind'] == 'image_to_3d':
                save(root / 'status.json', {'state': 'RUNNING', 'stage': 'generation_3d', 'events': events})
                source_image = source
                source = generate_cpu(spec, config, root, source_image)
                if digest(source_image) != expected:
                    raise ValueError('L’image source a changé pendant la génération')
                spec['generated_sha256'] = digest(source)
                events.append({'stage': 'generation_3d', 'backend': spec['backend'], 'device': 'CPU'})
            else:
                check_glb(source)
        blender = Path(config.get('blender', shutil.which('blender') or '')).expanduser()
        if not blender.is_file():
            raise FileNotFoundError('Blender est introuvable')
        width = config.get('preview_width', 640)
        height = config.get('preview_height', 360)
        samples = config.get('samples', 16)
        if any(type(x) is not int for x in (width, height, samples)) or not (160 <= width <= 1920 and 90 <= height <= 1080 and 1 <= samples <= 128):
            raise ValueError('Paramètres de rendu hors limites')
        worker = {'kind': 'environment' if spec['kind'] == 'environment' else 'mesh_cleanup', 'root': str(root), 'width': width, 'height': height,
                  'samples': samples, 'plan': spec.get('plan'), 'source': str(source) if source else None,
                  'ratio': spec.get('ratio', 1.0), 'smooth_shading': spec.get('smooth_shading', spec['kind'] == 'image_to_3d'),
                  'smooth_iterations': spec.get('smooth_iterations', 0)}
        save(root / 'plan.json', spec)
        save(root / 'blender_task.json', worker)
        cmd = [str(blender), '--background', '--factory-startup', '--disable-autoexec', '--python-exit-code', '1', '--threads', '2', '--python',
               str(HERE / 'blender_forge.py'), '--', str(root / 'blender_task.json')]
        save(root / 'status.json', {'state': 'RUNNING', 'stage': 'blender', 'events': events})
        with (root / 'blender.log').open('wb') as log:
            process = subprocess.run(cmd, cwd=root, stdout=log, stderr=subprocess.STDOUT, timeout=900, check=False,
                                     env={**os.environ, 'CUDA_VISIBLE_DEVICES': '', 'OMP_NUM_THREADS': '2'})
        events.append({'stage': 'blender', 'exit_code': process.returncode})
        if process.returncode:
            raise RuntimeError('Blender a échoué : consulter blender.log')
        main = root / ('scene.glb' if spec['kind'] == 'environment' else 'asset.glb')
        result_info = check_glb(main)
        if spec['kind'] == 'image_to_3d' and (spec['backend'] == 'sf3d' or spec.get('texture', False)) and not result_info['images']:
            raise ValueError('La texture ne figure plus dans le GLB final')
        files = [main, root / 'scene.blend', root / 'preview.png', root / 'report.json']
        for file in files:
            if not file.is_file() or file.stat().st_size < 32:
                raise ValueError('Fichier de sortie absent ou incomplet : ' + file.name)
        if (root / 'preview.png').read_bytes()[:8] != b'\x89PNG\r\n\x1a\n':
            raise ValueError('Aperçu PNG invalide')
        artifacts = {key: {'path': p.name, 'bytes': p.stat().st_size, 'sha256': digest(p)}
                     for key, p in zip(('glb', 'blend', 'preview', 'report'), files)}
        if spec['kind'] == 'image_to_3d':
            artifacts['raw_glb'] = {'path': source.name, 'bytes': source.stat().st_size, 'sha256': digest(source)}
        if source and digest(source) != spec.get('generated_sha256', spec['input_sha256']):
            raise ValueError('Le fichier source de travail a été modifié')
        state = {'state': 'COMPLETED', 'stage': 'done', 'events': events, 'artifacts': artifacts,
                 'result': artifacts['glb'], 'seconds': round(time.monotonic() - start, 2),
                 'limits': ['Décors procéduraux limités à trois familles', 'La qualité visuelle doit être vérifiée',
                            'Pas de rigging ni de correction anatomique universelle']}
        save(root / 'status.json', state)
        return state
    except Exception as exc:
        save(root / 'status.json', {'state': 'BLOCKED', 'error': str(exc), 'events': events})
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--task', type=Path, required=True)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        task = json.loads(args.task.read_text(encoding='utf-8'))
        config = json.loads(args.config.read_text(encoding='utf-8'))
        execute(task, config, args.output)
        return 0
    except Exception as exc:
        print('3D BLOCKED:', exc, file=sys.stderr)
        return 1


def environment_requested(request):
    if not isinstance(request, str):
        return False
    scene = re.search(r'\b(?:d[ée]cors?|environnements?|sc[èe]nes?)\b', request, re.I)
    other = re.search(r'\b(?:vid[ée]o|film|clip|musique|chanson|personnages?|humains?|animer|anim[ée]s?|anim(?:ation|ations)|dialogue|parler|rigg?ing)\b', request, re.I)
    if not scene or other:
        return False
    try:
        plan_environment(request)
        return True
    except ValueError:
        return False


def plan_environment(request):
    if not isinstance(request, str) or not 1 <= len(request.strip()) <= 2000:
        raise ValueError('La demande doit contenir entre 1 et 2000 caractères')
    text = request.casefold()
    if re.search(r'\b(?:fid[èe]le|identique|exacte?|reconstitution|photograph\w*|monument|gaillac|foucaud)\b', text):
        raise ValueError('Reconstitution fidèle d’un lieu non prise en charge par les décors procéduraux')
    if re.search(r'western|cowboy|cow-boy|saloon|far west|désert|desert', text):
        preset = 'western'
    elif re.search(r'parc|jardin|forêt|foret|arbre|woodland|forest', text):
        preset = 'park'
    elif re.search(r'rue|ville|village|place|street|town', text):
        preset = 'street'
    else:
        raise ValueError('Décor inconnu : préciser parc, rue ou western')
    return {'preset': preset, 'planner': 'rules'}


if __name__ == '__main__':
    raise SystemExit(main())
