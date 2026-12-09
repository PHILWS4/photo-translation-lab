"""Validate bundled-fixture device feature checks against the Mac reference."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import median


def summarize(report, reference):
    if report['status']!='COMPLETE' or report['errors'] or not report['environment'].startswith('ios-physical-device-'):
        raise ValueError('A complete physical-device run is required')
    refs={x['sample']:x['features'] for x in reference['cases']}
    rows=report['cases']
    identities=[(r['sample'],r['repetition']) for r in rows]
    if len(identities)!=len(set(identities)) or set(identities)!={(s,i) for s in refs for i in range(6)}:
        raise ValueError('Missing or duplicate image/repetition')
    max_delta=0.
    for r in rows:
        if not r['valid_conditions'] or any(r[side]['application_state']!=0 or r[side]['thermal_state']!=0 or r[side]['low_power_mode'] for side in ('before','after')):
            raise ValueError('Invalid device conditions')
        f=r['features']; elapsed=f['extraction_ms']
        if isinstance(elapsed,bool) or not math.isfinite(elapsed) or elapsed<=0:
            raise ValueError('Invalid measured time')
        if r['phase']!=('first_per_image' if r['repetition']==0 else 'repeat'):
            raise ValueError('Incorrect timing phase')
        for k,v in refs[r['sample']].items():
            actual=f[k]
            if isinstance(v,float):
                if not isinstance(actual,(int,float)) or not math.isfinite(actual) or not math.isclose(v,actual,rel_tol=0,abs_tol=1e-9):
                    raise ValueError('Feature mismatch: '+k)
                max_delta=max(max_delta,abs(v-actual))
            elif actual!=v:
                raise ValueError('Input or algorithm identity mismatch: '+k)
    repeats=[r['features']['extraction_ms'] for r in rows if r['repetition']>0]
    return {'status':'VERIFIED','environment':report['environment'],'device_hardware':report['device_hardware'],
        'app_build':report['app_build'],'feature_version':report['feature_version'],'recorded_at_utc':report['recorded_at_utc'],
        'images':len(refs),'first_per_image_records':len(refs),'repeat_records':len(repeats),'maximum_feature_delta_from_mac':max_delta,
        'repeat_ms':{'min':min(repeats),'median':median(repeats),'max':max(repeats)},
        'per_image':[{'sample':s,'first_ms':next(r['features']['extraction_ms'] for r in rows if r['sample']==s and r['repetition']==0),
                      'repeat_median_ms':median(r['features']['extraction_ms'] for r in rows if r['sample']==s and r['repetition']>0)} for s in sorted(refs)],
        'scope':'Eight bundled synthetic fixtures only; no real-photo accuracy or AUTO benefit claim. Only the first overall sample includes process-first extraction. File read, UI and serialization excluded from extraction_ms; hash included.'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('report',type=Path);p.add_argument('reference',type=Path);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():p.error('Output already exists')
    result=summarize(json.loads(a.report.read_text()),json.loads(a.reference.read_text()))
    result['report_sha256']=hashlib.sha256(a.report.read_bytes()).hexdigest()
    result['reference_sha256']=hashlib.sha256(a.reference.read_bytes()).hexdigest()
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open('x') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
