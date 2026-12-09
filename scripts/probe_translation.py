"""Compare fixed greedy and opt-in beam search; output is diagnostic, not accuracy."""
import argparse
import hashlib
import json
import platform
from pathlib import Path
from lab.core import Engines, PipelineError, fingerprint
from lab.experimental_decoding import CONFIG, translate_candidate


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cases', type=Path, help='JSON list of {id, text, group}; original input never rewritten')
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    cases = json.loads(args.cases.read_text())
    if not cases or len({c['id'] for c in cases}) != len(cases):
        p.error('Empty or duplicate cases')
    if args.output.exists():
        p.error('Output exists; use a new file')
    engine = Engines()
    results = []
    for case in cases:
        row = {'case': case}
        for method in ['baseline', 'beam4']:
            try:
                result = ({'text': engine.translate([{'segment_id': '0', 'text': case['text']}])[0]['text']}
                          if method == 'baseline' else translate_candidate(engine, case['text']))
                row[method] = {'status': 'SUCCESS', **result}
            except PipelineError as exc:
                row[method] = {'status': 'ERROR', 'error': str(exc)}
        results.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
    result = {'scope': 'Mac-only diagnostic; selected development cases, no accuracy or phone latency claims',
              'platform': platform.platform(), 'baseline': fingerprint(), 'candidate': CONFIG,
              'cases_sha256': hashlib.sha256(args.cases.read_bytes()).hexdigest(),
              'implementation_sha256': hashlib.sha256((Path(__file__).resolve().parents[1] / 'lab/experimental_decoding.py').read_bytes()).hexdigest(),
              'results': results}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)


if __name__ == '__main__':
    main()
