#!/usr/bin/env python3
"""ABL CPU studio: install verified upstream tools and run real jobs, no implicit downloads."""
import argparse, hashlib, json, os, platform, re, shutil, subprocess, sys, tarfile, tempfile, time, urllib.request
from pathlib import Path

REPOS={'sd':'https://github.com/leejet/stable-diffusion.cpp.git','fastsd':'https://github.com/rupeshs/fastsdcpu.git'}
BLENDER_BASE='https://download.blender.org/release/Blender4.5/'
BLENDER_VERSION='4.5.1'
BLENDER_ARCHIVE=f'blender-{BLENDER_VERSION}-linux-x64.tar.xz'
MODEL_REPO='kostakoff/stable-diffusion-v1-5-GGUF'
MODEL_FILE='v1-5-pruned_Q4_0.gguf'

def sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()
def digest(s):
    if not re.fullmatch(r'[0-9a-fA-F]{64}',s): raise ValueError('SHA-256 attendu (64 caractères hexadécimaux)')
    return s.lower()
def verify(p,s):
    if sha(p)!=digest(s): raise ValueError('SHA-256 incorrect : '+str(p))
def run(cmd, **kw):
    return subprocess.run([str(x) for x in cmd],check=True,**kw)
def write_json(p,d):
    p=Path(p); p.write_text(json.dumps(d,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
def require_new(p):
    if p.exists(): raise FileExistsError(str(p))
def executable(p):
    p=Path(p).expanduser().resolve()
    if not p.is_file() or not os.access(p,os.X_OK): raise FileNotFoundError(f'Exécutable absent : {p}')
    return p
def download(url,p):
    p=Path(p);require_new(p)
    part=p.with_name(p.name+'.part');require_new(part)
    try:
        with urllib.request.urlopen(url,timeout=60) as r, part.open('xb') as f: shutil.copyfileobj(r,f,1024*1024)
        part.rename(p)
    finally:
        if part.exists(): part.unlink()
def checkout(kind,dest,revision):
    # Full immutable commit expected; never clone arbitrary user URLs.
    if not re.fullmatch(r'[0-9a-fA-F]{40}',revision): raise ValueError('Commit Git complet de 40 caractères requis')
    require_new(dest); dest.parent.mkdir(parents=True,exist_ok=True)
    run(['git','clone','--no-checkout',REPOS[kind],dest],timeout=1800)
    run(['git','checkout','--detach',revision],cwd=dest,timeout=300)
    actual=subprocess.check_output(['git','rev-parse','HEAD'],cwd=dest,text=True).strip()
    if actual.lower()!=revision.lower(): raise ValueError('Commit inattendu')
    run(['git','submodule','update','--init','--recursive'],cwd=dest,timeout=1800)
    return actual

def install_sd(a):
    dest=Path(a.dest).resolve(); rev=checkout('sd',dest,a.revision)
    run(['cmake','-S',dest,'-B',dest/'build','-DCMAKE_BUILD_TYPE=Release'],timeout=600)
    # Build only the local CLI. A full build also tries to install the web
    # frontend with pnpm, which is unrelated to local CPU inference.
    run(['cmake','--build',dest/'build','--target','sd-cli','--config','Release','-j',str(a.jobs)],timeout=3600)
    bins=[p for p in (dest/'build').rglob('sd-cli') if p.is_file() and os.access(p,os.X_OK)]
    if len(bins)!=1: raise RuntimeError(f'sd-cli introuvable ou ambigu : {bins}')
    run([bins[0],'--help'],timeout=30)
    write_json(dest/'abl-install.json',{'repo':REPOS['sd'],'commit':rev,'binary':str(bins[0]),'sha256':sha(bins[0]),'verified':'CLI help, no image generation yet'})
    print(bins[0])

def install_fastsd(a):
    dest=Path(a.dest).resolve();rev=checkout('fastsd',dest,a.revision)
    if not shutil.which('uv'): raise RuntimeError('Installer uv depuis https://docs.astral.sh/uv/ avant cette étape')
    # Upstream installer, explicit opt-in via install-fastsd. No GPU options requested.
    run(['bash','install.sh'],cwd=dest,timeout=3600,env={**os.environ,'DEVICE':'CPU'})
    write_json(dest/'abl-install.json',{'repo':REPOS['fastsd'],'commit':rev,'verified':'upstream installer exited successfully; OpenVINO/model/inference not yet validated'})

def blender_checksum(p):
    for line in Path(p).read_text().splitlines():
        parts=line.split(maxsplit=1)
        if len(parts)==2 and parts[1].lstrip('* ')==BLENDER_ARCHIVE: return digest(parts[0])
    raise ValueError('Somme officielle absente pour '+BLENDER_ARCHIVE)
def install_blender(a):
    if platform.system()!='Linux' or platform.machine() not in ('x86_64','AMD64'): raise RuntimeError('Installateur portable prévu pour Linux x86_64 ; Windows : WSL2 ou Blender officiel natif')
    dest=Path(a.dest).resolve();require_new(dest);dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        tmp=Path(temp); archive=tmp/BLENDER_ARCHIVE; checks=tmp/'checks.sha256'
        if a.archive:
            if not a.sha256: raise ValueError('--sha256 officiel obligatoire avec --archive')
            archive=Path(a.archive).resolve(); expected=digest(a.sha256)
        else:
            download(BLENDER_BASE+f'blender-{BLENDER_VERSION}.sha256',checks);expected=blender_checksum(checks)
            if a.sha256 and digest(a.sha256)!=expected: raise ValueError('Empreinte fournie différente de la somme officielle')
            download(BLENDER_BASE+BLENDER_ARCHIVE,archive)
        verify(archive,expected)
        unpack=tmp/'unpack';unpack.mkdir()
        with tarfile.open(archive,'r:xz') as t: t.extractall(unpack,filter='data')
        roots=list(unpack.iterdir());
        if len(roots)!=1 or not (roots[0]/'blender').is_file(): raise RuntimeError('Structure Blender inattendue')
        roots[0].rename(dest)
    b=executable(dest/'blender');run([b,'--version'],timeout=60)
    write_json(dest/'abl-install.json',{'source':BLENDER_BASE+BLENDER_ARCHIVE,'archive_sha256':expected,'binary_sha256':sha(b),'verified':'version only; run blender-smoke for Cycles'})

def fetch_model(a):
    if not re.fullmatch(r'[0-9a-fA-F]{40}',a.revision): raise ValueError('Commit Hugging Face complet requis')
    p=Path(a.output).resolve();require_new(p);p.parent.mkdir(parents=True,exist_ok=True)
    # Community quantization, must validate license and checksum before running.
    expected=digest(a.sha256)
    with tempfile.TemporaryDirectory(dir=p.parent) as t:
        f=Path(t)/MODEL_FILE;download(f'https://huggingface.co/{MODEL_REPO}/resolve/{a.revision}/{MODEL_FILE}',f);verify(f,expected);f.rename(p)
    write_json(p.with_suffix(p.suffix+'.json'),{'repo':MODEL_REPO,'filename':MODEL_FILE,'revision':a.revision,'sha256':expected,'license':'check upstream SD 1.5 and community model card; not Apache-2.0'})

def restore_parts(directory,output,manifest):
    root=Path(directory).resolve(strict=True);out=Path(output).resolve();require_new(out)
    parts=manifest.get('parts',[])
    if not parts:raise ValueError('Aucune partie de modèle')
    expected=digest(manifest['sha256'])
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='abl-model-',dir=out.parent) as temp:
        assembled=Path(temp)/'assembled.gguf';h=hashlib.sha256()
        with assembled.open('xb') as target:
            for item in parts:
                name=item['name'];part=(root/name).resolve()
                if not part.is_relative_to(root) or not part.is_file():raise ValueError('Partie absente ou chemin invalide : '+name)
                if part.stat().st_size!=item['size']:raise ValueError('Taille de partie incorrecte : '+name)
                verify(part,item['sha256'])
                with part.open('rb') as source:
                    for block in iter(lambda:source.read(1024*1024),b''): target.write(block);h.update(block)
        if h.hexdigest()!=expected:raise ValueError('SHA-256 du modèle reconstitué incorrect')
        with out.open('xb') as target,assembled.open('rb') as source:shutil.copyfileobj(source,target,1024*1024)
    return out

def check_png(p,w=None,h=None):
    from PIL import Image
    with Image.open(p) as im:
        if im.format!='PNG': raise ValueError('PNG attendu')
        size=im.size;im.verify()
    if w and size!=(w,h): raise ValueError(f'Taille inattendue : {size}')
    return size

def generate(a):
    b=executable(a.binary);m=Path(a.model).resolve();verify(m,a.sha256)
    out=Path(a.output).resolve();require_new(out);require_new(out.with_suffix('.json'))
    if out.suffix.lower()!='.png': raise ValueError('Sortie .png requise')
    if any(v<256 or v>1536 or v%64 for v in (a.width,a.height)): raise ValueError('Dimensions multiples de 64, 256–1536')
    if not 1<=a.steps<=100 or not 1<=a.threads<=64: raise ValueError('Steps/threads hors limites')
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        p=Path(tmp)/'image.png';start=time.monotonic()
        cmd=[b,'-m',m,'-p',a.prompt,'-n',a.negative,'-W',a.width,'-H',a.height,'--steps',a.steps,'--seed',a.seed,'-t',a.threads,'-o',p]
        if a.sampling_method:cmd.extend(['--sampling-method',a.sampling_method])
        if a.scheduler:cmd.extend(['--scheduler',a.scheduler])
        if a.cfg_scale is not None:cmd.extend(['--cfg-scale',a.cfg_scale])
        run(cmd,timeout=a.timeout);size=check_png(p,a.width,a.height);p.rename(out)
    write_json(out.with_suffix('.json'),{'engine':'stable-diffusion.cpp','binary_sha256':sha(b),'model_sha256':digest(a.sha256),'seed_requested':a.seed,'steps':a.steps,'sampling_method':a.sampling_method,'scheduler':a.scheduler,'cfg_scale':a.cfg_scale,'size':size,'prompt':a.prompt,'negative_prompt':a.negative,'elapsed_seconds':round(time.monotonic()-start,2),'png_sha256':sha(out)})

def blender_smoke(a):
    b=executable(a.binary);d=Path(a.output).resolve();require_new(d);d.mkdir(parents=True)
    script=Path(__file__).with_name('blender_smoke.py')
    run([b,'-b','--factory-startup','--disable-autoexec','--python-exit-code','1','-t',a.threads,'-P',script,'--',d],timeout=600)
    check_png(d/'frame.png',320,180)
    if not (d/'scene.blend').is_file(): raise RuntimeError('Scène source absente')
    print('Cycles CPU : rendu PNG et fichier BLEND vérifiés')

def doctor(a):
    data={'platform':platform.platform(),'python':sys.version.split()[0],'cpu_count':os.cpu_count(),'git':shutil.which('git'),'cmake':shutil.which('cmake'),'uv':shutil.which('uv'),'sd_cli':shutil.which('sd-cli'),'blender':shutil.which('blender'),'ffmpeg':shutil.which('ffmpeg'),'note':'Existence des exécutables seulement, pas une preuve d’inférence.'}
    for path in ['/sys/fs/cgroup/memory.max','/sys/fs/cgroup/cpu.max']:
        if Path(path).exists(): data[Path(path).name]=Path(path).read_text().strip()
    print(json.dumps(data,indent=2,ensure_ascii=False))

def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='command',required=True)
    q=s.add_parser('doctor');q.set_defaults(fn=doctor)
    for name,fn in [('install-sd',install_sd),('install-fastsd',install_fastsd)]:
        q=s.add_parser(name);q.add_argument('dest');q.add_argument('--revision',required=True);q.add_argument('--accept-install',action='store_true',required=True)
        if name=='install-sd':q.add_argument('--jobs',type=int,default=2,choices=range(1,17))
        q.set_defaults(fn=fn)
    q=s.add_parser('install-blender');q.add_argument('dest');q.add_argument('--archive');q.add_argument('--sha256');q.add_argument('--accept-install',action='store_true',required=True);q.set_defaults(fn=install_blender)
    q=s.add_parser('fetch-model');q.add_argument('output');q.add_argument('--revision',required=True);q.add_argument('--sha256',required=True);q.add_argument('--accept-download',action='store_true',required=True);q.set_defaults(fn=fetch_model)
    q=s.add_parser('restore-parts');q.add_argument('directory',type=Path);q.add_argument('output',type=Path);q.add_argument('--manifest',type=Path,required=True);q.set_defaults(fn=lambda a:print(restore_parts(a.directory,a.output,json.loads(a.manifest.read_text(encoding='utf-8')))))
    q=s.add_parser('generate');q.add_argument('output');q.add_argument('--binary',required=True);q.add_argument('--model',required=True);q.add_argument('--sha256',required=True);q.add_argument('--prompt',required=True);q.add_argument('--negative',default='');q.add_argument('--width',type=int,default=512);q.add_argument('--height',type=int,default=512);q.add_argument('--steps',type=int,default=20);q.add_argument('--seed',type=int,default=42);q.add_argument('--threads',type=int,default=4);q.add_argument('--timeout',type=int,default=1800);q.add_argument('--sampling-method');q.add_argument('--scheduler');q.add_argument('--cfg-scale',type=float);q.set_defaults(fn=generate)
    q=s.add_parser('blender-smoke');q.add_argument('output');q.add_argument('--binary',required=True);q.add_argument('--threads',type=int,default=4);q.set_defaults(fn=blender_smoke)
    a=p.parse_args()
    try:a.fn(a)
    except Exception as e: print(f'ERREUR : {e}',file=sys.stderr);return 1
    return 0
if __name__=='__main__': sys.exit(main())
