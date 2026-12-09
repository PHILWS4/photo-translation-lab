import copy
import pytest
from scripts.compare_prediction_ranks import compare


def evaluation():
    return {'source_trials_sha256':'same','method':'fixture','folds':[{'held_out_sha256':'img','cases':[
        {'mode':f'S{i}','status':'COMPARED','errors':{'compute_ms':{'actual':i+1,'predicted':4-i}}} for i in range(4)]}]}


def test_selection_uses_predictions_not_actual_oracle():
    r=compare([evaluation()]);choice=r['rows'][0]['choices']['fixture']
    assert choice['selected_compute_only']=='S3' and choice['oracle_compute_regret_ms']==3
    assert not choice['agrees_with_compute_oracle']


def test_missing_plan_excluded_from_denominator():
    e=evaluation();e['folds'][0]['cases'].pop()
    r=compare([e]);assert r['compared_images']==0 and r['excluded_images']==['img']
    assert r['methods']['fixture']['median_compute_regret_ms'] is None


def test_mixed_evidence_or_invalid_cost_rejected():
    a=evaluation();b=copy.deepcopy(a);b.update(method='other',source_trials_sha256='different')
    with pytest.raises(ValueError):compare([a,b])
    a['folds'][0]['cases'][0]['errors']['compute_ms']['predicted']=float('nan')
    with pytest.raises(ValueError):compare([a])
