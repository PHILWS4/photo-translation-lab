"""Offline review queue, not an accuracy evaluator. Does not change benchmark data."""
import argparse
import collections
import hashlib
import json
from pathlib import Path

try:
    from .analyze_ios_benchmark import summarize
except ImportError:
    from analyze_ios_benchmark import summarize


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def repetition_flags(text):
    # Deliberately conservative: repeated 2..8 character units at least three times.
    # A flag asks for human inspection; it does not establish a translation error.
    compact = ''.join(c for c in text if c.isalnum())
    for width in range(2, 9):
        for start in range(len(compact) - width * 3 + 1):
            unit = compact[start:start + width]
            if compact[start:start + width * 3] == unit * 3:
                return ["repeated_phrase_review"]
    return []


def collect(rows):
    variants = {}
    errors = collections.Counter()
    counts = collections.Counter()
    seen = set()
    for row in rows:
        if row['phase'] != 'formal':
            continue
        m = row['measurement']
        identity = (row['batch_id'], m['task_id'])
        if identity in seen:
            raise ValueError('Duplicate task across audit inputs')
        seen.add(identity)
        counts[row['outcome']] += 1
        if row['outcome'] != 'SUCCESS':
            errors[(row['batch_id'], row['sample_id'], row['mode'], row['outcome'], row.get('error', ''))] += 1
            continue
        source, target = row['segments'], row['translations']
        if len(source) != len(target) or not all(isinstance(s, str) for s in source + target):
            raise ValueError('Invalid or unaligned successful output')
        # Keep exact line boundaries and model identity; do not merge merely similar text.
        key = digest([row['input_sha256'], m['model'], source, target])
        if key not in variants:
            variants[key] = {
                'variant_id': key, 'input_sha256': row['input_sha256'], 'model': m['model'],
                'segments': source, 'translations': target, 'occurrences': [],
                'flags': [{'segment_index': i, 'flags': repetition_flags(t)}
                          for i, t in enumerate(target) if repetition_flags(t)],
                'human_review': {'status': 'pending', 'reference_english': None,
                                 'reference_chinese': None, 'ocr_issues': None,
                                 'translation_issues': None, 'reviewer': None},
            }
        variants[key]['occurrences'].append({
            'batch_id': row['batch_id'], 'sample_id': row['sample_id'], 'mode': row['mode'],
            'task_id': m['task_id'], 'sequence': row['sequence'],
        })
    return {'schema_version': 1, 'counts': dict(counts),
            'interpretation': 'Review queue only. Flags are heuristics, not accuracy scores. Unflagged output may be wrong. Repeats are not independent images.',
            'variants': sorted(variants.values(), key=lambda v: v['variant_id']),
            'failures': [dict(zip(['batch_id', 'sample_id', 'mode', 'outcome', 'error'], k), count=v)
                         for k, v in sorted(errors.items())]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('batches', type=Path, nargs='+')
    parser.add_argument('--output', type=Path, required=True,
                        help='New local JSON file; contains OCR and translation text, do not publish automatically')
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Output already exists; use a new path to preserve human annotations')
    rows, sources = [], []
    for batch in args.batches:
        summary = summarize(batch)  # Reject incomplete/corrupt batches before generating a review queue.
        if summary['phase'] != 'formal':
            raise ValueError('Only formal batches are accepted')
        rows.extend(json.loads(line) for line in (batch / 'trials.jsonl').read_text().splitlines())
        sources.append({'batch_id': summary['batch_id'], 'trials_sha256': summary['raw_trials_sha256']})
    result = collect(rows)
    result['sources'] = sources
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps({'counts': result['counts'], 'unique_success_variants': len(result['variants']),
                      'flagged_variants': sum(bool(v['flags']) for v in result['variants'])}, ensure_ascii=False))


if __name__ == '__main__':
    main()
