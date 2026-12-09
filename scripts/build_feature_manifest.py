"""Find exact historical input bytes by SHA256; do not rely on candidate filenames."""
import argparse
import hashlib
import json
from pathlib import Path


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--batches',nargs='+',type=Path,required=True)
    p.add_argument('--images',nargs='+',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():p.error('Output already exists')
    expected={s['sha256'] for b in a.batches for s in json.loads((b/'config.json').read_text())['samples']}
    found={}
    for folder in a.images:
        for f in sorted(folder.iterdir()):
            if f.is_file() and f.suffix.lower() in ('.png','.jpg','.jpeg','.bin'):
                sha=hashlib.sha256(f.read_bytes()).hexdigest()
                if sha in expected:found.setdefault(sha,str(f.resolve()))
    if set(found)!=expected:raise ValueError(f'Missing {len(expected-set(found))} exact experiment inputs')
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open('x') as f:json.dump([{'path':found[s],'sha256':s} for s in sorted(expected)],f,indent=2)
    print(f'Located {len(found)} exact inputs; originals unchanged')


if __name__=='__main__':main()
