"""Restore a published Au Bon Livre model release with all file and chunk checks."""
import argparse, hashlib, json, os, re, shutil, tempfile, urllib.request, time
from pathlib import Path, PurePosixPath

BASE='https://api.github.com/repos/cardebook/goia/releases/tags/'
DOWNLOAD='https://github.com/cardebook/goia/releases/download/'
def get(url):
    return urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'ABL-model-restore/1.0','Accept-Encoding':'identity'}),timeout=120)
def download(url,dest,size,sha):
    for attempt in range(3):
        h=hashlib.sha256();n=0
        try:
            with get(url) as r,dest.open('wb') as f:
                while b:=r.read(1024*1024):
                    f.write(b);h.update(b);n+=len(b)
            if n==size and h.hexdigest()==sha: return
            raise ValueError(f'Integrity mismatch: {dest.name}')
        except Exception:
            dest.unlink(missing_ok=True)
            if attempt==2: raise
            time.sleep(2**attempt)
def restore(tag, target):
    if not re.fullmatch(r'abl-[a-z0-9-]+',tag) or target.exists(): raise ValueError('Use a published ABL tag and a new target directory')
    with get(BASE+tag) as r: release=json.load(r)
    if release['draft'] or release['tag_name']!=tag: raise ValueError('Release not published')
    assets={a['name']:a for a in release['assets'] if a['state']=='uploaded'}
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent,prefix='.abl-restore-') as tmp:
        root=Path(tmp)/'model';root.mkdir()
        a=assets['manifest.json'];dig=a['digest']
        if not dig.startswith('sha256:'): raise ValueError('No verified manifest digest')
        manifest_path=Path(tmp)/'manifest.json'
        download(DOWNLOAD+tag+'/manifest.json',manifest_path,a['size'],dig[7:])
        manifest=json.loads(manifest_path.read_text())
        seen=set()
        for row in manifest['files']:
            n=row['path'];rel=PurePosixPath(n)
            if rel.is_absolute() or '..' in rel.parts or '\\' in n or ':' in n or n in seen: raise ValueError('Unsafe or duplicate path')
            seen.add(n)
            path=root.joinpath(*rel.parts);path.parent.mkdir(parents=True,exist_ok=True)
            h=hashlib.sha256();total=0
            with path.open('xb') as f:
                for p in row['parts']:
                    name=p['asset']
                    if not re.fullmatch(r'f\d+-p\d+\.part',name): raise ValueError('Invalid part')
                    a=assets[name]
                    if a['size']!=p['size'] or a['digest']!='sha256:'+p['sha256']: raise ValueError('Release asset differs from manifest')
                    temp=Path(tmp)/'part'
                    download(DOWNLOAD+tag+'/'+name,temp,p['size'],p['sha256'])
                    with temp.open('rb') as src:
                        while b:=src.read(1024*1024): f.write(b);h.update(b);total+=len(b)
                    temp.unlink()
            if total!=row['size'] or h.hexdigest()!=row['sha256'] or (row.get('upstream_sha256') and row['upstream_sha256']!=h.hexdigest()): raise ValueError('Invalid reconstructed file '+n)
        shutil.copyfile(manifest_path,root/'ABL_MANIFEST.json')
        for name,a in assets.items():
            if re.fullmatch(r'LICENSE-[A-Z0-9.-]+\.txt',name):
                download(DOWNLOAD+tag+'/'+name,root/name,a['size'],a['digest'].removeprefix('sha256:'))
        if target.exists(): raise FileExistsError(target)
        os.rename(root,target)
    print(f'Restored {len(seen)} verified files to {target}')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('tag');p.add_argument('target',type=Path);a=p.parse_args();restore(a.tag,a.target)
