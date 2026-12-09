import copy
import pytest
from scripts.analyze_image_features import summarize


def fixture():
    features={'version':'test-feature','input_sha256':'fixture-hash','dark_fraction':0.25}
    reference={'cases':[{'sample':'test','features':features}]}
    state={'application_state':0,'thermal_state':0,'low_power_mode':False}
    rows=[dict(sample='test',repetition=i,phase='first_per_image' if i==0 else 'repeat',
               features={**features,'extraction_ms':i+1.0},before=dict(state),after=dict(state),valid_conditions=True) for i in range(6)]
    return dict(status='COMPLETE',errors=[],environment='ios-physical-device-test',device_hardware='fixture-not-real',
                app_build='test',feature_version='test-feature',recorded_at_utc='fixture',cases=rows),reference


def test_first_cost_not_pooled_with_repeats():
    r,ref=fixture();r['cases'][0]['features']['extraction_ms']=1000
    s=summarize(r,ref)
    assert s['repeat_ms']==dict(min=2,median=4,max=6)
    assert s['per_image'][0]['first_ms']==1000


def test_duplicate_or_abnormal_rows_rejected():
    for mutate in [lambda r:r['cases'].append(copy.deepcopy(r['cases'][0])),
                   lambda r:r['cases'][0]['after'].update(thermal_state=1),
                   lambda r:r['cases'][1].update(phase='first_per_image')]:
        r,ref=fixture();mutate(r)
        with pytest.raises(ValueError):summarize(r,ref)


def test_changed_features_and_invalid_costs_rejected():
    for key,value in [('dark_fraction',.8),('extraction_ms',float('nan')),('input_sha256','wrong')]:
        r,ref=fixture();r['cases'][0]['features'][key]=value
        with pytest.raises(ValueError):summarize(r,ref)
