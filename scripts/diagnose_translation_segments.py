"""Isolate translation failures using the fixed Mac engine; not a performance benchmark."""
import argparse
import hashlib
import json
from pathlib import Path
from lab.core import Engines, PipelineError, fingerprint, organize, preprocess


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('image', type=Path)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    if args.output.exists():
        p.error('Output exists; choose a new diagnostic file')
    data = args.image.read_bytes()
    engine = Engines()
    segments = organize(engine.recognize(preprocess(data)))
    results = []
    for segment in segments:
        row = {'segment': segment}
        try:
            row.update(status='SUCCESS', translation=engine.translate([segment])[0]['text'])
        except PipelineError as exc:
            row.update(status='ERROR', error=str(exc))
        results.append(row)
        print(f"segment {segment['segment_id']}: {row['status']}", flush=True)
    result = {'input_sha256': hashlib.sha256(data).hexdigest(), 'model': fingerprint(),
              'scope': 'Mac server P/O/C, independently translated each segment; diagnostic only, not a phone benchmark',
              'results': results}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)


if __name__ == '__main__':
    main()
