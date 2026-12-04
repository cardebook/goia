#!/usr/bin/env python3
"""Restore pinned CPU models from their public upstream hosts; inference stays local."""
import argparse
import base64
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import subprocess
import sys
import tarfile
import tempfile
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
SKILLS = HERE.parent
TRIPOSR_CONFIG = SKILLS / 'animation-studio' / 'triposr_config.yaml'
HF = 'https://huggingface.co/'
TRIPOSR = {
    'url': HF + 'stabilityai/TripoSR/resolve/5b521936b01fbe1890f6f9baed0254ab6351c04a/model.ckpt?download=true',
    'sha256': '429e2c6b22a0923967459de24d67f05962b235f79cde6b032aa7ed2ffcd970ee',
    'size': 1677246742,
}
DREAMSHAPER = {
    'url': HF + 'darkmaniac7/TokForge-DreamShaper-LCM-GGUF-q4/resolve/1a3a27b1a0cb5fbec3950ee436a824945ce8e8d7/dreamshaper-7-lcm-q4_0.gguf?download=true',
    'sha256': '8b080d29432a3185936585971cca09236eea3a018161dd0af11b6f59b5dc4dfb',
    'size': 1625041920,
}
MOSS_REPOS = {
    'MOSS-Audio-Tokenizer-Nano-ONNX': 'ceff0d0749bfb3fa2d61149794ec6feef0d1e1ae',
    'MOSS-TTS-Nano-100M-ONNX': '1a901c370ea95b087bb36ed0b6e227c51c9801ef',
}
SUPERTONIC = {
    'url': 'https://github.com/k2-fsa/sherpa-onnx/releases/download/v2.0.3/sherpa-onnx-wasm-simd-2.0.3-sherpa-onnx-supertonic-3-tts-int8-2026-05-11.tar.bz2',
    'sha256': '93d129dc4ab79f0bc3cbdd86a32a143ff40724e761df9a1f7eb360456bf626b7',
    'size': 132117599,
    'files': {
        'sherpa-onnx-tts.js': {'sha256': 'bf7ddc328d63eb26b933c8beba8a933edd21a37209e9049354375d604fc0c2b3', 'size': 41427},
        'sherpa-onnx-wasm-main-tts.data': {'sha256': 'c0d883ea0d96e11567e78547b8ee789302324f268af949e5a779f7f8651a8203', 'size': 145300764},
        'sherpa-onnx-wasm-main-tts.js': {'sha256': 'c50224c678405a09a78d8038628bc5d6887495d7ce3d81eff53421fca6d19a08', 'size': 83913},
        'sherpa-onnx-wasm-main-tts.wasm': {'sha256': '724ab167ff5d93e1fdcc1744bd78fca3a0aaf94fc2b263ef9ff2ea5116781833', 'size': 13743323},
    },
}
BLENDER = {
    'url': 'https://ftp.nluug.nl/graphics/blender/release/Blender4.5/blender-4.5.1-linux-x64.tar.xz',
    'sha256': '085a7ed4ed80c3cb66783bad76f236f39897de5d33884abd133e0c6db94c0f14',
    'size': 375503560,
}

def sha256(path):
    with Path(path).open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()

def ensure_file(url, destination, expected, size=None):
    """Stream to a temporary file, verify, then publish atomically without overwrite."""
    if not re.fullmatch(r'[0-9a-f]{64}', expected):
        raise ValueError('Empreinte SHA-256 invalide')
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    def valid_existing():
        if destination.is_symlink() or not destination.is_file():
            raise ValueError('Chemin de modèle existant invalide : ' + str(destination))
        if (size is not None and destination.stat().st_size != size) or sha256(destination) != expected:
            raise ValueError('Fichier existant différent : ' + str(destination))
    if destination.exists() or destination.is_symlink():
        valid_existing()
        return 'cached'
    temp_name = None
    try:
        with tempfile.NamedTemporaryFile(prefix='.abl-download-', dir=destination.parent, delete=False) as target:
            temp_name = target.name
            request = Request(url, headers={'User-Agent': 'AuBonLivre-CPU-Vault/1.0', 'Accept-Encoding': 'identity'})
            with urlopen(request, timeout=120) as source:
                digest = hashlib.sha256()
                total = 0
                while True:
                    block = source.read(1024 * 1024)
                    if not block:
                        break
                    total += len(block)
                    if size is not None and total > size:
                        raise ValueError('Fichier téléchargé trop volumineux')
                    target.write(block)
                    digest.update(block)
        if (size is not None and total != size) or digest.hexdigest() != expected:
            raise ValueError('Fichier téléchargé non conforme : ' + destination.name)
        try:
            os.link(temp_name, destination)
        except FileExistsError:
            valid_existing()
            return 'cached'
        return 'downloaded'
    finally:
        if temp_name:
            Path(temp_name).unlink(missing_ok=True)

def restore_triposr(directory):
    directory = Path(directory)
    ensure_file(TRIPOSR['url'], directory / 'model.ckpt', TRIPOSR['sha256'], TRIPOSR.get('size'))
    ensure_file(TRIPOSR_CONFIG.as_uri(), directory / 'config.yaml', sha256(TRIPOSR_CONFIG))
    return directory

def restore_dreamshaper(path):
    ensure_file(DREAMSHAPER['url'], path, DREAMSHAPER['sha256'], DREAMSHAPER['size'])
    return Path(path)

def moss_entries():
    return json.loads((SKILLS / 'voiceforge' / 'moss_cpu' / 'MODELS.sha256.json').read_text(encoding='utf-8'))

def moss_url(folder, filename):
    return HF + 'OpenMOSS-Team/' + folder + '/resolve/' + MOSS_REPOS[folder] + '/' + quote(filename) + '?download=true'

def restore_moss(directory):
    directory = Path(directory)
    entries = moss_entries()
    validated = []
    for path, expected in entries.items():
        rel = PurePosixPath(path)
        if len(rel.parts) != 2 or rel.parts[0] not in MOSS_REPOS or rel.parts[1] in ('.', '..') or '\\' in path:
            raise ValueError('Chemin de modèle MOSS invalide : ' + path)
        validated.append((rel, expected))
    for rel, expected in validated:
        ensure_file(moss_url(rel.parts[0], rel.parts[1]), directory.joinpath(*rel.parts), expected)
    return directory

def source_manifest():
    return json.loads((HERE / 'TRIPOSR_SOURCE.json').read_text(encoding='utf-8'))

def source_url(path):
    commit = source_manifest()['commit']
    return 'https://raw.githubusercontent.com/cardebook/goia/' + commit + '/studio/abl-cpu-v35/' + path

def safe_relative(path):
    rel = PurePosixPath(path)
    if not rel.parts or rel.is_absolute() or '..' in rel.parts or '\\' in path or ':' in path:
        raise ValueError('Chemin de fichier invalide : ' + path)
    return rel

def restore_triposr_source(directory):
    directory = Path(directory).resolve()
    entries = source_manifest()['source']
    for entry in entries:
        safe_relative(entry['path'])
    for entry in entries:
        rel = safe_relative(entry['path'])
        target = directory.joinpath(*rel.parts)
        if not target.resolve().is_relative_to(directory):
            raise ValueError('Chemin source hors du dossier de destination')
        ensure_file(source_url('vendor/TripoSR/' + entry['path']), target, entry['sha256'], entry['size'])
    return directory

def rigby_manifest():
    return json.loads((HERE / 'RIGBY_SOURCE.json').read_text(encoding='utf-8'))

def rigby_url(path):
    commit = rigby_manifest()['commit']
    return 'https://raw.githubusercontent.com/cardebook/goia/' + commit + '/studio/abl-cpu-v35/rigby/' + path

def restore_rigby(directory):
    directory = Path(directory).resolve()
    entries = rigby_manifest()['files']
    for entry in entries:
        rel = safe_relative(entry['path'])
        if not directory.joinpath(*rel.parts).resolve().is_relative_to(directory):
            raise ValueError('Chemin Rigby hors du dossier de destination')
    def one(entry):
        rel = safe_relative(entry['path'])
        ensure_file(rigby_url(entry['path']), directory.joinpath(*rel.parts), entry['sha256'], entry['size'])
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(one, entries))
    return directory

def restore_supertonic(directory):
    directory = Path(directory).resolve()
    if directory.exists():
        raise FileExistsError('Dossier de voix déjà présent : ' + str(directory))
    directory.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='abl-supertonic-', dir=directory.parent) as temp:
        temp = Path(temp)
        archive = temp / 'supertonic.tar.bz2'
        ensure_file(SUPERTONIC['url'], archive, SUPERTONIC['sha256'], SUPERTONIC['size'])
        root = temp / 'voice'
        runtime = root / 'runtime'
        runtime.mkdir(parents=True)
        seen = set()
        with tarfile.open(archive, 'r|bz2') as tar:
            for member in tar:
                name = PurePosixPath(member.name).name
                if name not in SUPERTONIC['files']:
                    continue
                spec = SUPERTONIC['files'][name]
                if name in seen or not member.isfile() or member.size != spec['size']:
                    raise ValueError('Archive de voix non conforme : ' + name)
                seen.add(name)
                digest = hashlib.sha256()
                with tar.extractfile(member) as src, (runtime / name).open('xb') as dst:
                    while block := src.read(1024 * 1024):
                        dst.write(block)
                        digest.update(block)
                if digest.hexdigest() != spec['sha256']:
                    raise ValueError('Empreinte de voix incorrecte : ' + name)
        if seen != set(SUPERTONIC['files']):
            raise ValueError('Archive de voix incomplète')
        (root / 'SHA256.json').write_text(json.dumps({n: s['sha256'] for n, s in SUPERTONIC['files'].items()}, indent=2) + '\n', encoding='utf-8')
        if directory.exists():
            raise FileExistsError(directory)
        os.rename(root, directory)
    return directory

def pypi_wheel_url(item):
    filename = item['filename']
    project, version = filename.split('-')[:2]
    request = Request('https://pypi.org/pypi/' + quote(project) + '/' + quote(version) + '/json',
                      headers={'User-Agent': 'AuBonLivre-CPU-Vault/1.0'})
    with urlopen(request, timeout=120) as response:
        metadata = json.load(response)
    matches = [x for x in metadata['urls'] if x['filename'] == filename and
               x['digests']['sha256'] == item['sha256'] and x['size'] == item['size']]
    if len(matches) != 1:
        raise ValueError('Dépendance absente ou différente sur PyPI : ' + filename)
    url = matches[0]['url']
    parsed = urlparse(url)
    if parsed.scheme != 'https' or parsed.hostname != 'files.pythonhosted.org':
        raise ValueError('Hôte de téléchargement PyPI inattendu')
    return url

def restore_triposr_wheels(directory):
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    manifest = source_manifest()
    def one(item):
        filename = item['filename']
        if safe_relative(filename).name != filename:
            raise ValueError('Nom de wheel invalide')
        target = directory / filename
        if target.exists() or target.is_symlink():
            ensure_file('', target, item['sha256'], item['size'])
            return
        if filename.startswith(('antlr4_python3_runtime-', 'torchmcubes-')):
            key = filename.split('-')[0]
            encoded = manifest['bundled_wheels'][key]
            with tempfile.TemporaryDirectory(prefix='abl-wheel-', dir=directory) as temp:
                archive = Path(temp) / 'wheel.base64'
                ensure_file(source_url(encoded['path']), archive, encoded['sha256'], encoded['size'])
                decoded = Path(temp) / filename
                decoded.write_bytes(base64.b64decode(archive.read_bytes()))
                ensure_file(decoded.as_uri(), target, item['sha256'], item['size'])
        elif filename.startswith('torch-'):
            url = 'https://download.pytorch.org/whl/cpu/' + quote(filename)
            ensure_file(url, target, item['sha256'], item['size'])
        else:
            ensure_file(pypi_wheel_url(item), target, item['sha256'], item['size'])
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(one, manifest['wheels']))
    return directory

def moss_wheels_manifest():
    return json.loads((HERE / 'MOSS_LINUX_WHEELS.json').read_text(encoding='utf-8'))

def restore_moss_wheels(directory):
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    def one(item):
        filename = item['filename']
        if safe_relative(filename).name != filename:
            raise ValueError('Nom de wheel invalide')
        target = directory / filename
        if target.exists() or target.is_symlink():
            ensure_file('', target, item['sha256'], item['size'])
        else:
            ensure_file(pypi_wheel_url(item), target, item['sha256'], item['size'])
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(one, moss_wheels_manifest()))
    return directory

def setup_runtime(directory, kind):
    if platform.system() != 'Linux' or platform.machine() not in ('x86_64', 'AMD64') or sys.version_info[:2] != (3, 12):
        raise RuntimeError('Installation automatique testée pour Linux x86-64 avec Python 3.12')
    root = Path(directory).resolve()
    marker = root / 'abl-runtime.json'
    venv = root / 'venv'
    if venv.exists() and not marker.is_file():
        raise FileExistsError('Environnement existant non géré : ' + str(venv))
    if marker.exists():
        state = json.loads(marker.read_text(encoding='utf-8'))
        if state.get('kind') != kind:
            raise ValueError('Cet environnement appartient à un autre moteur')
    root.mkdir(parents=True, exist_ok=True)
    marker.write_text(json.dumps({'kind': kind, 'status': 'preparing'}, indent=2) + '\n', encoding='utf-8')
    if kind == 'triposr':
        restore_triposr_source(root / 'source' / 'TripoSR')
        restore_triposr_wheels(root / 'wheels')
        requirements = HERE / 'TRIPOSR_REQUIREMENTS.txt'
    else:
        restore_moss_wheels(root / 'wheels')
        requirements = SKILLS / 'voiceforge' / 'moss_cpu' / 'requirements.txt'
    if not venv.exists():
        subprocess.run([sys.executable, '-m', 'venv', str(venv)], check=True, timeout=300)
    python = venv / 'bin' / 'python'
    command = [str(python), '-m', 'pip', 'install', '--no-index', '--find-links', str(root / 'wheels')]
    if kind == 'triposr':
        command.append('--no-deps')
    command.extend(['-r', str(requirements)])
    subprocess.run(command, check=True, timeout=1800)
    imports = 'import torch,torchmcubes,transformers,trimesh' if kind == 'triposr' else 'import numpy,onnxruntime,sentencepiece'
    subprocess.run([str(python), '-c', imports], check=True, timeout=120)
    marker.write_text(json.dumps({'kind': kind, 'status': 'ready', 'python': str(python)}, indent=2) + '\n', encoding='utf-8')
    return root

def setup_triposr(directory):
    return setup_runtime(directory, 'triposr')

def setup_moss(directory):
    return setup_runtime(directory, 'moss')

def setup_blender(directory):
    directory = Path(directory).resolve()
    if directory.exists():
        raise FileExistsError('Dossier Blender déjà présent : ' + str(directory))
    if platform.system() != 'Linux' or platform.machine() not in ('x86_64', 'AMD64'):
        raise RuntimeError('Blender portable automatique prévu pour Linux x86-64')
    directory.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='abl-blender-', dir=directory.parent) as temp:
        archive = Path(temp) / 'blender.tar.xz'
        ensure_file(BLENDER['url'], archive, BLENDER['sha256'], BLENDER['size'])
        installer = SKILLS / 'cpu-studio' / 'cpu_studio.py'
        subprocess.run([sys.executable, str(installer), 'install-blender', str(directory),
                        '--archive', str(archive), '--sha256', BLENDER['sha256'], '--accept-install'],
                       check=True, timeout=1800)
    return directory

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model', choices=('triposr', 'dreamshaper', 'moss', 'triposr-source', 'triposr-wheels', 'moss-wheels', 'setup-triposr', 'setup-moss', 'rigby', 'supertonic', 'setup-blender'))
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    result = {'triposr': restore_triposr, 'dreamshaper': restore_dreamshaper, 'moss': restore_moss,
              'triposr-source': restore_triposr_source, 'triposr-wheels': restore_triposr_wheels,
              'moss-wheels': restore_moss_wheels, 'setup-triposr': setup_triposr, 'setup-moss': setup_moss,
              'rigby': restore_rigby, 'supertonic': restore_supertonic, 'setup-blender': setup_blender}[args.model](args.destination)
    print('Modèle vérifié et disponible :', result)

if __name__ == '__main__':
    main()
