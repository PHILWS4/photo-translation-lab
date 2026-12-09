"""Paired original/terminal-period probe. Diagnostic only, never auto-fixes OCR."""
import argparse
import hashlib
import json
from pathlib import Path
from lab.core import Engines, PipelineError, fingerprint


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('texts', type=Path, help='JSON list of unique English strings')
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    texts = json.loads(args.texts.read_text())
    if not texts or not all(isinstance(t, str) and t.strip() for t in texts) or len(set(texts)) != len(texts):
        p.error('Expected unique nonempty strings')
    if args.output.exists():
        p.error('Output exists; choose a new path')
    engine = Engines()
    rows = []
    for text in texts:
        punctuated = text if text.rstrip().endswith(('.', '!', '?')) else text.rstrip() + '.'
        row = {'original_input': text, 'period_input': punctuated, 'input_changed': text != punctuated}
        for key, value in [('original', text), ('period', punctuated)]:
            if key == 'period' and value == text:
                row[key] = dict(row['original'])
                continue
            try:
                row[key] = {'status': 'SUCCESS', 'text': engine.translate([{'segment_id': '0', 'text': value}])[0]['text']}
            except PipelineError as exc:
                row[key] = {'status': 'ERROR', 'error': str(exc)}
        rows.append(row)
        print(f'{len(rows)}/{len(texts)}', flush=True)
    result = {'scope': 'Development diagnosis, not reference translation or phone experiment',
              'model': fingerprint(), 'treatment': 'terminal-period-only-v1',
              'input_sha256': hashlib.sha256(args.texts.read_bytes()).hexdigest(), 'results': rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)


if __name__ == '__main__':
    main()
