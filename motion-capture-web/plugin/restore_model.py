"""Restore only published ABL model releases; fail closed on missing hashes."""
import argparse, hashlib, json, os, re, shutil, tempfile, time, urllib.request, zipfile
from pathlib import Path, PurePosixPath
CONFIG=json.loads(Path(__file__).with_name('MODELS.json').read_text())
API='https://api.github.com/repos/cardebook/goia/releases'
BASE='https://github.com/cardebook/goia/releases/download/'
def get(url):
    return urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'ABL-model-restore/1.0','Accept-Encoding':'identity'}),timeout=120)
def get_json(url):
    with get(url) as r: return json.load(r)
def verify(path,size,sha):
    with path.open('rb') as f: digest=hashlib.file_digest(f,'sha256').hexdigest()
    if path.stat().st_size!=size or digest!=sha: raise ValueError(f'Integrity mismatch: {path.name}')
def download(url,dest,size,sha):
    if not re.fullmatch('[a-f0-9]{64}',sha): raise ValueError('Missing SHA-256')
    for attempt in range(3):
        try:
            with get(url) as r,dest.open('wb') as f: shutil.copyfileobj(r,f,1024*1024)
            verify(dest,size,sha);return
        except Exception:
            dest.unlink(missing_ok=True)
            if attempt==2: raise
            time.sleep(2**attempt)
def family(tag):
    for key,v in CONFIG['families'].items():
        if re.fullmatch(r'abl-'+re.escape(key)+r'-[a-f0-9]{12}(?:-r\d+)?',tag): return v
    raise ValueError('Unrecognized model tag')
def safe(root,n):
    rel=PurePosixPath(n)
    if not rel.parts or rel.is_absolute() or '..' in rel.parts or '\\' in n or ':' in n: raise ValueError('Unsafe path')
    return root.joinpath(*rel.parts)
def asset_hash(a):
    d=a.get('digest') or ''
    if not d.startswith('sha256:'): raise ValueError('No published SHA-256')
    return d[7:]
def list_models():
    for r in get_json(API+'?per_page=100'):
        if r['draft']: continue
        tag=r['tag_name']
        if tag==CONFIG['mediapipe']['tag'] or (any(a['name']=='manifest.json' for a in r['assets']) and any(re.fullmatch('abl-'+re.escape(k)+r'-[a-f0-9]{12}(?:-r\d+)?',tag) for k in CONFIG['families'])):
            print(tag, r['html_url'])
def restore(tag,target):
    cfg=family(tag)
    if target.exists(): raise FileExistsError(target)
    release=get_json(API+'/tags/'+tag)
    if release['draft'] or release['tag_name']!=tag: raise ValueError('Release not published')
    assets={a['name']:a for a in release['assets'] if a['state']=='uploaded'}
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent,prefix='.abl-restore-') as tmp:
        tmp=Path(tmp);root=tmp/'model';root.mkdir()
        a=assets['manifest.json'];sha=asset_hash(a)
        if tag==cfg.get('verified_tag') and sha!=cfg['manifest_sha256']: raise ValueError('Pinned manifest changed')
        m=tmp/'manifest.json';download(BASE+tag+'/manifest.json',m,a['size'],sha)
        manifest=json.loads(m.read_text())
        if manifest['repo']!=cfg['repo'] or manifest['license']!=cfg['license'] or not manifest['revision'].startswith(tag.split('-')[-2] if re.search(r'-r\d+$',tag) else tag.split('-')[-1]): raise ValueError('Unexpected model provenance')
        seen=set()
        for row in manifest['files']:
            n=row['path'];path=safe(root,n)
            if path in seen: raise ValueError('Duplicate path')
            seen.add(path);path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('xb') as f:
                for p in row['parts']:
                    name=p['asset']
                    if not re.fullmatch(r'f\d+-p\d+\.part',name): raise ValueError('Invalid part name')
                    a=assets[name]
                    if a['size']!=p['size'] or asset_hash(a)!=p['sha256']: raise ValueError('Release asset differs from manifest')
                    temp=tmp/'part';download(BASE+tag+'/'+name,temp,p['size'],p['sha256'])
                    with temp.open('rb') as src: shutil.copyfileobj(src,f,1024*1024)
                    temp.unlink()
            verify(path,row['size'],row['sha256'])
            if row.get('upstream_sha256') and row['upstream_sha256']!=row['sha256']: raise ValueError('Upstream SHA mismatch')
        shutil.copyfile(m,root/'ABL_MANIFEST.json')
        for name,a in assets.items():
            if re.fullmatch(r'LICENSE-[A-Z0-9.-]+\.txt',name): download(BASE+tag+'/'+name,root/name,a['size'],asset_hash(a))
        if target.exists(): raise FileExistsError(target)
        os.rename(root,target)
    print(f'Restored {len(seen)} verified files to {target}')
def media(target,archive):
    if target.exists(): raise FileExistsError(target)
    c=CONFIG['mediapipe'];target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent,prefix='.abl-media-') as tmp:
        tmp=Path(tmp);root=tmp/'model';root.mkdir()
        if archive is None:
            archive=tmp/'pack.zip';download(BASE+c['tag']+'/'+c['asset'],archive,c['size'],c['sha256'])
        else: verify(archive,c['size'],c['sha256'])
        with zipfile.ZipFile(archive) as z:
            for i in z.infolist():
                p=safe(root,i.filename)
                if (i.external_attr>>16)&0o170000==0o120000: raise ValueError('Symlink forbidden')
                if i.is_dir(): p.mkdir(parents=True,exist_ok=True);continue
                p.parent.mkdir(parents=True,exist_ok=True)
                with z.open(i) as src,p.open('xb') as f: shutil.copyfileobj(src,f)
        for row in json.loads((root/'manifest.json').read_text()): verify(safe(root,row['filename']),row['size'],row['sha256'])
        if target.exists(): raise FileExistsError(target)
        os.rename(root,target)
    print('MediaPipe bundles verified and restored')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True);s.add_parser('list');r=s.add_parser('restore');r.add_argument('tag');r.add_argument('target',type=Path);m=s.add_parser('mediapipe');m.add_argument('target',type=Path);m.add_argument('--archive',type=Path);a=p.parse_args()
    if a.cmd=='list': list_models()
    elif a.cmd=='restore': restore(a.tag,a.target)
    else: media(a.target,a.archive)
