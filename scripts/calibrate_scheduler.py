"""Build a traceable historical baseline from one complete iOS benchmark batch."""
import argparse
import json
from pathlib import Path
from analyze_ios_benchmark import summarize
from lab.calibration import fit, evaluate_leave_image_out, METHODS


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('batch', type=Path)
    p.add_argument('--output', required=True, type=Path)
    p.add_argument('--method', choices=METHODS, default='constant-v1')
    p.add_argument('--features', type=Path, help='ImageFeatureBatch JSON; required for content estimator')
    args = p.parse_args()
    if args.output.exists():
        p.error('Output exists; choose a new directory')
    summary = summarize(args.batch)
    if summary['phase'] != 'formal':
        p.error('A complete formal batch is required')
    rows = [json.loads(line) for line in (args.batch / 'trials.jsonl').read_text().splitlines()]
    result = fit(rows)
    result['source_trials_sha256'] = summary['raw_trials_sha256']
    features = None
    if args.features:
        from lab.content_features import load_features
        features = load_features(json.loads(args.features.read_text()))
    if args.method in ('nearest-content-zscore-v1','stage-log-ridge-v1') and features is None:
        p.error('Content estimator requires --features')
    evaluation = evaluate_leave_image_out(rows, method=args.method, features=features)
    if args.features:
        import hashlib
        evaluation['feature_file_sha256'] = hashlib.sha256(args.features.read_bytes()).hexdigest()
    evaluation['source_trials_sha256'] = summary['raw_trials_sha256']
    args.output.mkdir(parents=True)
    for name, value in [('calibration.json', result), ('leave-image-out.json', evaluation)]:
        (args.output / name).write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps({k: result[k] for k in ['batch_id','formal_records','used_success_records','outcomes','excluded']},ensure_ascii=False))


if __name__ == '__main__':
    main()
