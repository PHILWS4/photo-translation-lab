"""Download pinned float32 controls into ignored results/, never production models/."""
import argparse
import hashlib
import json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import requests

REVISION = '046f55aec303cdee3e0318604406d4df20f1e8ea'
REPOSITORY = 'Xenova/opus-mt-en-zh'
# LFS SHA256/size read from the official pinned-revision tree API, 2026-12-04.
FILES = {
    'encoder_model.onnx': (209938220, '6948db6bbc4869581eddf935d8486ca96388e4395c06a86c35e4051cb11373b9'),
    'decoder_model.onnx': (235603669, 'd06abec46352b4ba6a024bd77e6a9521bc2bd2a00943d194673c0e5b48c91509'),
}


def verify(path, size, expected):
    if path.stat().st_size != size:
        raise ValueError(f'Size mismatch: {path.name}')
    digest = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            digest.update(chunk)
    if digest.hexdigest() != expected:
        raise ValueError(f'SHA256 mismatch: {path.name}')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--directory', type=Path, default=Path('results/fp32-control'))
    p.add_argument('--endpoint', default='https://huggingface.co')
    args = p.parse_args()
    root = Path(__file__).resolve().parents[1]
    directory = args.directory.resolve()
    if not directory.is_relative_to(root/'results'):
        p.error('Controls must stay inside this repository results/ directory')
    if not args.endpoint.startswith('https://'):
        p.error('HTTPS required')
    directory.mkdir(parents=True, exist_ok=True)

    def fetch(item):
        name, (size, sha) = item
        path = directory/name
        url = f'{args.endpoint.rstrip("/")}/{REPOSITORY}/resolve/{REVISION}/onnx/{name}'
        if path.exists():
            verify(path, size, sha)
        else:
            partial = path.with_suffix('.onnx.part')
            count, next_report = 0, 25*1024*1024
            with requests.get(url, stream=True, timeout=(30, 60)) as response:
                response.raise_for_status()
                with partial.open('wb') as f:
                    for chunk in response.iter_content(1024*1024):
                        count += len(chunk)
                        if count > size:
                            raise ValueError(f'Download exceeds pinned size: {name}')
                        f.write(chunk)
                        if count >= next_report:
                            print(f'{name}: {count}/{size}', flush=True)
                            next_report += 25*1024*1024
            verify(partial, size, sha)
            partial.replace(path)
        print(f'{name}: SHA256 verified', flush=True)
        return {'file':name,'size':size,'sha256':sha,'download_endpoint':args.endpoint}

    with ThreadPoolExecutor(max_workers=2) as pool:
        files=list(pool.map(fetch, FILES.items()))
    (directory/'manifest.json').write_text(json.dumps({
        'repository':REPOSITORY, 'revision':REVISION, 'role':'Mac-only float32 control',
        'metadata_source':f'https://huggingface.co/api/models/{REPOSITORY}/tree/{REVISION}/onnx',
        'files':files}, indent=2))


if __name__=='__main__':
    main()
