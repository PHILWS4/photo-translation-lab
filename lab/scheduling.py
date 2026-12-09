"""Pure cost prediction for future AUTO mode. Does not run or change fixed plans.

All supplied stage/payload estimates must be available at decision time. The
caller owns calibration, freshness, input validation and probe measurement.
No measured values are invented when estimates are absent.
"""
import math

PLANS = {'S0': ('client',)*4, 'S1': ('client','server','server','server'),
         'S2': ('client','client','client','server'), 'S3': ('server',)*4}
VERSION = 'partition-cost-v1'


def nonnegative(value, name, positive=False):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value < 0 or (positive and value == 0):
        raise ValueError(f'{name} must be a finite {"positive" if positive else "nonnegative"} number')
    return float(value)


def predict(profile):
    """JSON-compatible estimate in milliseconds. Missing information excludes a plan.

    profile: stage_ms:{client/server:{P,O,C,T}}, availability:{local_ocr,
    local_translation,server_ready,server_model_match}, network:{up_Bps,
    down_Bps,rtt_ms,queue_ms,health_ms}, payloads:{S1/S2/S3:{up_bytes,
    down_bytes,codec_ms}}, decision_ms. Models are already loaded. Costs include
    a single inference request RTT plus separately supplied health elapsed time.
    decision_ms is paid by every choice, including S0, if a probe was already run.
    """
    decision=nonnegative(profile['decision_ms'],'decision_ms')
    stage_ms=profile.get('stage_ms',{})
    availability=profile.get('availability',{})
    for k in ['local_ocr','local_translation','server_ready','server_model_match']:
        if not isinstance(availability.get(k),bool):
            raise ValueError(f'availability.{k} must be explicit boolean')
    for side,stages in stage_ms.items():
        for stage,value in stages.items():
            nonnegative(value,f'{side}.{stage}')
    network=profile.get('network')
    if network is not None:
        for k in ['up_Bps','down_Bps','rtt_ms','queue_ms','health_ms']:
            nonnegative(network[k],k,positive=k.endswith('Bps'))
    payloads=profile.get('payloads',{})
    for mode,payload in payloads.items():
        for k in ['up_bytes','down_bytes','codec_ms']:
            nonnegative(payload[k],f'{mode}.{k}')
    candidates=[]
    for mode,locations in PLANS.items():
        reasons=[]
        if mode in ('S0','S2') and not availability['local_ocr']:
            reasons.append('local_ocr_unavailable')
        if mode == 'S0' and not availability['local_translation']:
            reasons.append('local_translation_unavailable')
        if mode != 'S0':
            if not availability['server_ready']:
                reasons.append('server_unavailable')
            if not availability['server_model_match']:
                reasons.append('server_model_mismatch')
            if network is None:
                reasons.append('missing_network_estimate')
            if mode not in payloads:
                reasons.append('missing_payload_estimate')
        terms=[]
        for stage,side in zip('POCT',locations):
            if stage not in stage_ms.get(side,{}):
                reasons.append(f'missing_stage_estimate:{side}.{stage}')
            else:
                terms.append(stage_ms[side][stage])
        if reasons:
            candidates.append({'mode':mode,'feasible':False,'reasons':reasons,'predicted_ms':None})
            continue
        costs={'compute_ms':sum(terms),'upload_ms':0.,'download_ms':0.,'rtt_ms':0.,
               'queue_ms':0.,'codec_ms':0.,'health_ms':0.,'decision_ms':decision}
        if mode != 'S0':
            payload=payloads[mode]
            costs.update(upload_ms=1000*payload['up_bytes']/network['up_Bps'],
                         download_ms=1000*payload['down_bytes']/network['down_Bps'],
                         rtt_ms=network['rtt_ms'],queue_ms=network['queue_ms'],
                         codec_ms=payload['codec_ms'],health_ms=network['health_ms'])
        total=sum(costs.values())
        if not math.isfinite(total):
            raise ValueError('Predicted cost overflow')
        candidates.append({'mode':mode,'feasible':True,'reasons':[],
                           'predicted_ms':total,'components':costs})
    feasible=[c for c in candidates if c['feasible']]
    best=min(feasible,key=lambda c:(c['predicted_ms'],c['mode'])) if feasible else None
    return {'version':VERSION,'kind':'prediction_not_measurement','selected':best['mode'] if best else None,
            'status':'PREDICTED' if best else 'NO_FEASIBLE_PLAN','candidates':candidates}


def main():
    import argparse
    import hashlib
    import json
    from pathlib import Path
    p=argparse.ArgumentParser(description='Predict a partition from an explicitly supplied cost profile; does not execute a task')
    p.add_argument('profile',type=Path)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    if args.output.exists():p.error('Output exists; choose a new path')
    data=args.profile.read_bytes()
    profile=json.loads(data)
    if not isinstance(profile.get('provenance'),dict) or not profile['provenance'].get('kind'):
        p.error('Profile must declare provenance.kind (for example synthetic_fixture or calibrated_estimate)')
    result=predict(profile)
    result.update(profile_sha256=hashlib.sha256(data).hexdigest(),provenance=profile['provenance'])
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
