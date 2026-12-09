"""Export a pilot-derived development prior; never relabel pilot data as formal."""
import argparse, json, hashlib, statistics, math
from pathlib import Path
from scripts.analyze_ios_benchmark import summarize

def build(batch):
    s=summarize(batch)
    rows=[json.loads(l) for l in (batch/'trials.jsonl').read_text().splitlines()]
    rows=[r for r in rows if r['phase']==s['phase']]
    if any(r['outcome']!='SUCCESS' or any(r[k]['thermal_state']!=0 or r[k]['application_state']!=0 or r[k]['low_power_mode'] for k in ['before','after']) for r in rows):
        raise ValueError('Development exporter requires all successful, normal trials; retain failed batches separately')
    devices={r['measurement']['device_hardware'] for r in rows}
    if len(devices)!=1:raise ValueError('Mixed hardware')
    plans={}
    for mode in ['S0','S1','S2','S3']:
        by_image=[]
        for sid in s['input_sha256']:
            records=[r['measurement'] for r in rows if r['mode']==mode and r['sample_id']==sid]
            if not records:raise ValueError('Missing plan/image')
            parts=[]
            for m in records:
                server=sum(t['duration_ms'] for t in m['trace'] if t['location']=='server')
                outside=m['duration_ms']-m['request_ms']
                residual=m['request_ms']-server
                if not all(math.isfinite(v) and v>=0 for v in [outside,server,residual,m['health_check_ms']]):raise ValueError('Invalid timing residual')
                if mode!='S0' and m['health_check_ms']<=0:raise ValueError('Missing health reference')
                parts.append([outside,server,residual,m['health_check_ms']])
            by_image.append([statistics.median(v[i] for v in parts) for i in range(4)])
        vals=[statistics.median(v[i] for v in by_image) for i in range(4)]
        plans[mode]=dict(zip(['outside_http_ms','server_ms','request_residual_ms','reference_health_ms'],vals))
    return dict(version='auto-health-ratio-dev-v1',source_phase=s['phase'],source_batch=s['batch_id'],source_sha256=s['raw_trials_sha256'],hardware=next(iter(devices)),environment=s['metadata']['environment'],model=s['metadata']['server_model'],plans=plans,input_min=min(r['measurement']['input_bytes'] for r in rows),input_max=max(r['measurement']['input_bytes'] for r in rows),calibration_inputs=s['input_sha256'],limitations='Development median prior, conditional on successful runs. Health ratio is a heuristic, not bandwidth. No generalization or speedup claim.')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('batch',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=build(a.batch)
    with a.output.open('x') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
