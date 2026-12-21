"""Replay frozen AUTO scores against consecutive groups of four iOS trials."""
import csv
import json
import statistics as stats
import sys
from pathlib import Path

from scripts.analyze_ios_benchmark import summarize
from scripts.build_auto_profile import build


def read(path):
    return json.loads(path.read_bytes())


def replay(root, batch_id='win15-test-01'):
    profile = read(root / 'win15-profile.json')
    assert profile == build(root / 'win15-cal-01')
    batch = root / batch_id
    audit = summarize(batch)
    assert audit['metadata']['server_model'] == profile['model']
    assert audit['metadata']['environment'] == profile['environment']
    assert not set(audit['input_sha256'].values()) & set(profile['calibration_inputs'].values())
    rows = list(map(json.loads, (batch / 'trials.jsonl').read_bytes().splitlines()))
    assert len(rows) == 48 and [r['sequence'] for r in rows] == list(range(1, 49))
    modes = ['S0', 'S1', 'S2', 'S3']
    previous = []
    data = []
    for index in range(0, len(rows), 4):
        group = rows[index:index+4]
        assert len({(r['sample_id'], r['phase'], r['repetition']) for r in group}) == 1
        by = {r['mode']: r for r in group}
        assert set(by) == set(modes)
        if group[0]['phase'] == 'formal':
            scores = {}
            h = stats.median(previous) if len(previous) == 3 else None
            for m, p in profile['plans'].items():
                if m == 'S0':
                    scores[m] = p['outside_http_ms']
                elif h is not None:
                    scores[m] = (p['outside_http_ms'] + p['server_ms'] +
                                 p['request_residual_ms'] * h / p['reference_health_ms'] + h)
            selected = min(scores, key=lambda m: (scores[m], m))
            fields = dict(image=group[0]['sample_id'], repeat=group[0]['repetition'],
                          prior_health_ms=h, replay=selected)
            normal = all(r[k]['thermal_state'] == 0 and r[k]['application_state'] == 0
                         and not r[k]['low_power_mode'] for r in group for k in ['before','after'])
            success = all(r['outcome'] == 'SUCCESS' for r in group)
            for m in modes:
                row = by[m]
                measurement = row['measurement']
                assert measurement['device_hardware'] == profile['hardware']
                fields[m] = measurement['duration_ms'] if row['outcome'] == 'SUCCESS' else None
                fields[m+'_outcome'] = row['outcome']
                fields[m+'_pred'] = scores.get(m)
            equal = success and len({json.dumps([r['segments'], r['translations']]) for r in group}) == 1
            fields.update(normal=normal, equal=equal, complete=success)
            if normal and success:
                best = min(modes, key=fields.get)
                fields.update(best=best, hit=best == selected, gap_ms=fields[selected]-fields[best])
            data.append(fields)
        # Only earlier tasks provide network observations. Never inspect future measurements.
        previous = [r['measurement']['health_check_ms'] for r in group
                    if r['mode'] != 'S0' and r['outcome'] == 'SUCCESS' and r['measurement']['health_check_ms'] > 0]
    assert len(data) == 9
    keys = list(dict.fromkeys(k for row in data for k in row))
    output = 'replay.csv' if batch_id == 'win15-test-01' else f'{batch_id}-replay.csv'
    with (root/output).open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=keys)
        writer.writeheader()
        writer.writerows(data)
    print('warmup, formal:', audit['warmup_attempts'], audit['formal_attempts'])
    for row in data:
        print(row['image'], row['repeat'], row['normal'], row['equal'], row['replay'],
              row.get('best'), [round(row[m] or 0) for m in modes])


if __name__ == '__main__':
    replay(Path(sys.argv[1]), *sys.argv[2:])
