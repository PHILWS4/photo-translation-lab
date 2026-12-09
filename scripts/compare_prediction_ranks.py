"""Offline compute-only ranking sensitivity. Excludes network, not an AUTO evaluation."""
import argparse
import json
import math
from pathlib import Path
from statistics import median


def compare(evaluations):
    if not evaluations or len({e['source_trials_sha256'] for e in evaluations})!=1:
        raise ValueError('Evaluations must share identical raw evidence')
    methods=[e['method'] for e in evaluations]
    if len(set(methods))!=len(methods):raise ValueError('Duplicate estimator')
    by_method={e['method']:{f['held_out_sha256']:f for f in e['folds']} for e in evaluations}
    hashes=set(by_method[methods[0]])
    if any(set(folds)!=hashes for folds in by_method.values()):raise ValueError('Different holdout images')
    rows=[];excluded=[]
    for sha in sorted(hashes):
        cases={m:{c['mode']:c for c in by_method[m][sha].get('cases',[]) if c['status']=='COMPARED'} for m in methods}
        if any(set(v)!=set(['S0','S1','S2','S3']) for v in cases.values()):
            excluded.append(sha);continue
        for method in methods:
            for case in cases[method].values():
                for key in ('actual','predicted'):
                    value=case['errors']['compute_ms'][key]
                    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<0:
                        raise ValueError('Invalid comparison cost')
        actual={m:cases[methods[0]][m]['errors']['compute_ms']['actual'] for m in cases[methods[0]]}
        if any(cases[method][m]['errors']['compute_ms']['actual']!=v for method in methods for m,v in actual.items()):
            raise ValueError('Mismatched evaluation targets')
        best=min(actual,key=lambda m:(actual[m],m));choices={}
        for method in methods:
            chosen=min(cases[method],key=lambda m:(cases[method][m]['errors']['compute_ms']['predicted'],m))
            choices[method]={'selected_compute_only':chosen,'agrees_with_compute_oracle':chosen==best,
                             'oracle_compute_regret_ms':actual[chosen]-actual[best]}
        rows.append({'input_sha256':sha,'oracle_fastest_compute':best,'choices':choices})
    return {'kind':'offline_compute_only_rank_sensitivity_not_auto','source_trials_sha256':evaluations[0]['source_trials_sha256'],
            'compared_images':len(rows),'excluded_images':excluded,'rows':rows,
            'methods':{m:{'oracle_agreement_count':sum(r['choices'][m]['agrees_with_compute_oracle'] for r in rows),
                          'median_compute_regret_ms':median(r['choices'][m]['oracle_compute_regret_ms'] for r in rows) if rows else None,
                          'max_compute_regret_ms':max((r['choices'][m]['oracle_compute_regret_ms'] for r in rows),default=None)} for m in methods},
            'limitations':['Omits all network/queue/codec/health/decision costs; cannot choose actual end-to-end fastest plan',
                           'Successful, normal-condition, all-four-plan comparison only; failed images excluded explicitly',
                           'Oracle uses held-out outcomes for retrospective scoring only, never for prediction']}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('evaluations',type=Path,nargs='+');p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():p.error('Output already exists')
    result=compare([json.loads(f.read_text()) for f in a.evaluations]);a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open('x') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps({'compared_images':result['compared_images'],'methods':result['methods']},ensure_ascii=False))


if __name__=='__main__':main()
