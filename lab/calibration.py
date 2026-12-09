"""Historical, per-batch constant baseline. No online AUTO or network estimates."""
import math
from collections import Counter, defaultdict
from statistics import median
from .scheduling import PLANS, nonnegative

VERSION = 'image-balanced-prior-v2'
METHODS = ('constant-v1', 'nearest-log-bytes-v1', 'nearest-content-zscore-v1', 'stage-log-ridge-v1')
CONTEXT_KEYS = ('device_hardware', 'execution_environment', 'client_version', 'client_preprocess', 'model')


def context(measurement):
    result = {k: measurement[k] for k in CONTEXT_KEYS}
    result['model'] = {k: v for k, v in measurement['model'].items() if k != 'preprocess'}
    return result


def conditions_ok(row):
    return all(row[s]['application_state'] == 0 and row[s]['thermal_state'] == 0
               and row[s]['low_power_mode'] is False for s in ('before', 'after'))


def fit(rows):
    """Use one batch only; give each distinct image equal weight, not each repeat.

    Failed and abnormal-condition trials remain in accounting, never in successful
    latency estimates. Do not interpret success-conditioned predictions as reliability.
    """
    rows = [r for r in rows if r['phase'] == 'formal']
    if not rows or len({r['batch_id'] for r in rows}) != 1:
        raise ValueError('Exactly one nonempty formal batch required')
    if len({r['measurement']['task_id'] for r in rows}) != len(rows):
        raise ValueError('Duplicate task')
    successes = [r for r in rows if r['outcome'] == 'SUCCESS']
    if not successes:
        raise ValueError('No successful calibration evidence')
    ctx = context(successes[0]['measurement'])
    if any(context(r['measurement']) != ctx for r in rows):
        raise ValueError('Mixed device, environment, preprocessing or model identity')
    preprocess_by_plan = {}
    for r in rows:
        mode = r['mode']; value = r['measurement']['model'].get('preprocess')
        if mode in preprocess_by_plan and preprocess_by_plan[mode] != value:
            raise ValueError('Preprocessing changed within a plan')
        preprocess_by_plan[mode] = value
    groups = defaultdict(list)
    excluded = Counter()
    for r in rows:
        m = r['measurement']; mode = r['mode']
        if mode not in PLANS or m['mode'] != mode or m['input_sha256'] != r['input_sha256'] or m['status'] != r['outcome']:
            raise ValueError('Inconsistent trial identity')
        if r['outcome'] != 'SUCCESS':
            excluded['outcome:' + r['outcome']] += 1
            continue
        if not conditions_ok(r):
            excluded['abnormal_conditions'] += 1
            continue
        if [(t['stage'], t['location']) for t in m['trace']] != list(zip('POCT', PLANS[mode])):
            raise ValueError('Stage allocation mismatch')
        for key in ('input_bytes', 'upload_body_bytes', 'download_body_bytes'):
            nonnegative(m[key], key)
        if mode == 'S0' and (m['upload_body_bytes'] or m['download_body_bytes']):
            raise ValueError('S0 must not transfer data')
        if mode == 'S3' and m['upload_body_bytes'] < m['input_bytes']:
            raise ValueError('S3 body smaller than raw input')
        for t in m['trace']:
            nonnegative(t['duration_ms'], t['stage'])
        groups[(r['input_sha256'], mode)].append(m)
    plans = {}
    for mode in PLANS:
        images = []
        for (sha, plan), ms in sorted(groups.items()):
            if plan != mode:
                continue
            if len({m['input_bytes'] for m in ms}) != 1 or ms[0]['input_bytes'] <= 0:
                raise ValueError('Inconsistent input size for an image')
            images.append({'input_sha256': sha, 'input_bytes': ms[0]['input_bytes'], 'observations': len(ms),
                'stage_ms': {s: median(m['trace'][i]['duration_ms'] for m in ms) for i, s in enumerate('POCT')},
                'upload_estimate_bytes': median(m['upload_body_bytes'] - (m['input_bytes'] if mode == 'S3' else 0) for m in ms),
                'download_bytes': median(m['download_body_bytes'] for m in ms)})
        if not images:
            plans[mode] = None
            continue
        plans[mode] = {'image_priors': images, 'image_count': len(images), 'observations': sum(x['observations'] for x in images),
            'stage_ms': {s: median(x['stage_ms'][s] for x in images) for s in 'POCT'},
            'upload_rule': 'input_bytes_plus_overhead' if mode == 'S3' else 'constant',
            'upload_estimate_bytes': median(x['upload_estimate_bytes'] for x in images),
            'download_bytes': median(x['download_bytes'] for x in images)}
    return {'version': VERSION, 'kind': 'historical_calibration_not_online_profile', 'context': ctx,
            'batch_id': rows[0]['batch_id'], 'training_input_sha256': sorted({r['input_sha256'] for r in rows}),
            'preprocess_by_plan': preprocess_by_plan, 'formal_records': len(rows), 'used_success_records': sum(len(v) for v in groups.values()),
            'excluded': dict(excluded), 'outcomes': dict(Counter(r['outcome'] for r in rows)), 'plans': plans,
            'limitations': ['Success-conditioned baseline; SUCCESS is not translation accuracy',
                'Constant image-balanced medians; no text-length oracle or held-out labels',
                'No network, queue, codec or health estimate; cannot select an end-to-end winner',
                'Historical context must match; server host/runtime and current readiness also need external verification']}


def estimate(calibration, expected_context, input_bytes, method='constant-v1', features=None, query_feature=None):
    if method not in METHODS:
        raise ValueError('Unknown calibration estimator')
    if expected_context != calibration['context']:
        raise ValueError('Calibration context mismatch; recalibration required')
    nonnegative(input_bytes, 'input_bytes', positive=True)
    if method in ('nearest-content-zscore-v1', 'stage-log-ridge-v1'):
        if features is None or query_feature is None or query_feature['input_bytes'] != input_bytes:
            raise ValueError('Content estimator requires matching predecision features')
    result = {}
    for mode, prior in calibration['plans'].items():
        if prior is None:
            result[mode] = None
            continue
        support = prior['image_priors']
        byte_sizes = [x['input_bytes'] for x in support]
        selected = None
        feature_distance = None
        if method == 'nearest-log-bytes-v1':
            selected = min(support, key=lambda x: (abs(math.log(input_bytes / x['input_bytes'])), x['input_sha256']))
            prior = selected
        if method == 'nearest-content-zscore-v1':
            from .content_features import nearest
            selected, feature_distance = nearest(support, features, query_feature)
            prior = selected
        stage_ms = dict(prior['stage_ms'])
        stage_regression = None
        if method == 'stage-log-ridge-v1':
            from .stage_prediction import predict_stages
            stage_ms, stage_regression = predict_stages(support, features, query_feature)
        result[mode] = {'method': method, 'feature_distance': feature_distance, 'stage_regression': stage_regression,
                       'reference_input_sha256': selected['input_sha256'] if selected else None,
                       'outside_calibration_byte_range': not min(byte_sizes) <= input_bytes <= max(byte_sizes),
                       'stage_ms': stage_ms, 'compute_ms': sum(stage_ms.values()),
                       'up_bytes': prior['upload_estimate_bytes'] + (input_bytes if mode == 'S3' else 0),
                       'down_bytes': prior['download_bytes']}
    return result


def evaluate_leave_image_out(rows, method='constant-v1', features=None):
    """Development diagnostic: remove ALL repetitions and modes of the held-out image."""
    rows = [r for r in rows if r['phase'] == 'formal']
    folds = []
    for sha in sorted({r['input_sha256'] for r in rows}):
        train = [r for r in rows if r['input_sha256'] != sha]
        test = [r for r in rows if r['input_sha256'] == sha]
        try:
            calibration = fit(train)
        except ValueError:
            # Corrupt data must not be silently classified as a missing estimate.
            if not any(r['outcome'] == 'SUCCESS' for r in train):
                folds.append({'held_out_sha256': sha, 'status': 'NO_TRAINING_SUCCESS'})
                continue
            raise
        assert sha not in calibration['training_input_sha256']
        predictions = estimate(calibration, context(test[0]['measurement']), test[0]['measurement']['input_bytes'], method=method,
                               features=features, query_feature=features[sha] if features is not None else None)
        cases = []
        for mode in PLANS:
            measured = [r for r in test if r['mode'] == mode and r['outcome'] == 'SUCCESS' and conditions_ok(r)]
            pred = predictions[mode]
            if not measured or pred is None:
                cases.append({'mode': mode, 'status': 'NO_VALID_SUCCESS_COMPARISON'})
                continue
            actual = {'compute_ms': median(sum(t['duration_ms'] for t in r['measurement']['trace']) for r in measured),
                      'up_bytes': median(r['measurement']['upload_body_bytes'] for r in measured),
                      'down_bytes': median(r['measurement']['download_body_bytes'] for r in measured)}
            errors = {k: {'actual': v, 'predicted': pred[k], 'absolute_error': abs(pred[k]-v),
                          'relative_error': abs(pred[k]-v)/v if v else None} for k, v in actual.items()}
            cases.append({'mode': mode, 'status': 'COMPARED', 'successful_repeats': len(measured),
                          'reference_input_sha256': pred['reference_input_sha256'],
                          'feature_distance': pred['feature_distance'],
                          'stage_regression': pred['stage_regression'],
                          'stage_errors': {s: {'predicted_ms': pred['stage_ms'][s],
                            'actual_median_ms': median(r['measurement']['trace'][i]['duration_ms'] for r in measured)} for i,s in enumerate('POCT')},
                          'outside_calibration_byte_range': pred['outside_calibration_byte_range'], 'errors': errors})
        folds.append({'held_out_sha256': sha, 'status': 'EVALUATED',
                      'training_images': calibration['training_input_sha256'],
                      'held_out_outcomes': dict(Counter(r['outcome'] for r in test)), 'cases': cases})
    return {'kind': 'leave_image_out_development_diagnostic_not_independent_test', 'method': method, 'folds': folds,
            'note': 'No winner or latency savings claimed. Failed held-out trials are counted, not fitted as fast tasks.'}
