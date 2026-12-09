import copy
import pytest
from lab.calibration import fit, estimate, evaluate_leave_image_out
from lab.scheduling import PLANS


def rows():
    result=[]
    for image,value in [('a',10),('b',20),('c',100)]:
        for mode, locations in PLANS.items():
            for repeat in range(2):
                result.append({'phase':'formal','batch_id':'batch','mode':mode,'outcome':'SUCCESS',
                    'input_sha256':image,'before':dict(application_state=0,thermal_state=0,low_power_mode=False),
                    'after':dict(application_state=0,thermal_state=0,low_power_mode=False),
                    'measurement':dict(task_id=f'{image}-{mode}-{repeat}',mode=mode,status='SUCCESS',
                        device_hardware='fixture-not-phone',execution_environment='synthetic',client_version='v1',
                        client_preprocess='client-P',model=dict(weights='fixed',preprocess='client-P' if mode=='S0' else 'server-P'),
                        input_sha256=image,input_bytes=1000,upload_body_bytes=0 if mode=='S0' else 1400,
                        download_body_bytes=0 if mode=='S0' else 200,
                        trace=[dict(stage=s,location=l,duration_ms=value) for s,l in zip('POCT',locations)])})
    return result


def test_image_weighting_and_known_input_payload():
    r=rows()
    for i in range(30):
        more=copy.deepcopy(r[0]);more['measurement']['task_id']=f'extra-{i}';r.append(more)
    c=fit(r); p=estimate(c,c['context'],5000)
    assert p['S0']['compute_ms']==80  # Not dominated by extra repeats of image a.
    assert p['S0']['up_bytes']==0 and p['S3']['up_bytes']==5400
    assert c['preprocess_by_plan']['S0']=='client-P'


def test_whole_image_holdout_excludes_all_repeats_and_plans():
    e=evaluate_leave_image_out(rows())
    for f in e['folds']:
        assert f['held_out_sha256'] not in f['training_images']
    f=next(f for f in e['folds'] if f['held_out_sha256']=='c')
    assert f['cases'][0]['errors']['compute_ms']==dict(actual=400,predicted=60,absolute_error=340,relative_error=.85)


def test_failure_and_conditions_not_fitted_or_erased():
    r=rows();r[0]['outcome']='ERROR';r[0]['measurement']['status']='ERROR';r[0]['measurement']['trace']=[]
    r[1]['after']['thermal_state']=1
    c=fit(r)
    assert c['excluded']=={'outcome:ERROR':1,'abnormal_conditions':1}
    assert c['used_success_records']==22 and c['plans']['S0']['image_count']==2


def test_context_and_identity_changes_rejected():
    for mutate in [lambda r:r[0]['measurement'].update(device_hardware='different'),
                   lambda r:r[0]['measurement'].update(execution_environment='new-OS'),
                   lambda r:r[0]['measurement']['model'].update(weights='changed'),
                   lambda r:r[0]['measurement']['model'].update(preprocess='changed'),
                   lambda r:r.append(copy.deepcopy(r[0])),
                   lambda r:r[0].update(batch_id='other')]:
        r=rows();mutate(r)
        with pytest.raises(ValueError):fit(r)
    c=fit(rows());other=copy.deepcopy(c['context']);other['execution_environment']='new-OS'
    with pytest.raises(ValueError):estimate(c,other,1000)


def test_invalid_measurements_and_no_training_success():
    r=rows();r[0]['measurement']['trace'][0]['duration_ms']=float('nan')
    with pytest.raises(ValueError):fit(r)
    r=rows()
    for x in r:
        x['outcome']='ERROR';x['measurement']['status']='ERROR'
    with pytest.raises(ValueError):fit(r)
    assert all(f['status']=='NO_TRAINING_SUCCESS' for f in evaluate_leave_image_out(r)['folds'])


def test_nearest_uses_only_predecision_size_and_training_image():
    r=rows()
    for x in r:
        x['measurement']['input_bytes']={'a':100,'b':300,'c':1000}[x['input_sha256']]
    c=fit(r);before=copy.deepcopy(c)
    p=estimate(c,c['context'],900,method='nearest-log-bytes-v1')
    assert p['S0']['reference_input_sha256']=='c' and p['S0']['compute_ms']==400
    assert p['S3']['up_bytes']==1300
    assert c==before
    e=evaluate_leave_image_out(r,method='nearest-log-bytes-v1')
    for fold in e['folds']:
        for case in fold['cases']:
            assert case['reference_input_sha256'] in fold['training_images']
            assert case['reference_input_sha256']!=fold['held_out_sha256']
    held_c=next(f for f in e['folds'] if f['held_out_sha256']=='c')
    assert all(c['outside_calibration_byte_range'] for c in held_c['cases'])
    with pytest.raises(ValueError):estimate(c,c['context'],900,method='unknown')


def test_content_holdout_never_uses_test_image_in_scaling_or_reference():
    from lab.content_features import VERSION
    r=rows()
    features={s:dict(version=VERSION,input_sha256=s,input_bytes=1000,oriented_width=100,oriented_height=100,
                    luma_mean=v,luma_stddev=.1,dark_fraction=.2,entropy_bits_16bins=1,
                    horizontal_edge_mean=.1,vertical_edge_mean=.1) for s,v in [('a',.4),('b',.6),('c',.9)]}
    e=evaluate_leave_image_out(r,method='nearest-content-zscore-v1',features=features)
    for f in e['folds']:
        for case in f['cases']:
            assert case['reference_input_sha256'] in f['training_images']
            assert case['feature_distance']['training_image_count']==2
    cfold=next(f for f in e['folds'] if f['held_out_sha256']=='c')
    assert cfold['cases'][0]['feature_distance']['training_mean'][3]==.5
    c=fit(r)
    with pytest.raises(ValueError):estimate(c,c['context'],1000,method='nearest-content-zscore-v1')


def test_stage_regression_keeps_payload_baseline_and_holds_out_whole_image():
    from lab.content_features import VERSION
    r=rows()
    features={s:dict(version=VERSION,input_sha256=s,input_bytes=1000,oriented_width=100,oriented_height=100,
                    luma_mean=v,luma_stddev=.1,dark_fraction=v,entropy_bits_16bins=1,
                    horizontal_edge_mean=.1,vertical_edge_mean=.1) for s,v in [('a',.4),('b',.6),('c',.9)]}
    c=fit(r);before=copy.deepcopy(c)
    baseline=estimate(c,c['context'],1000)
    fitted=estimate(c,c['context'],1000,method='stage-log-ridge-v1',features=features,query_feature=features['a'])
    assert c==before
    for mode in PLANS:
        assert fitted[mode]['up_bytes']==baseline[mode]['up_bytes']
        assert fitted[mode]['down_bytes']==baseline[mode]['down_bytes']
    e=evaluate_leave_image_out(r,method='stage-log-ridge-v1',features=features)
    for fold in e['folds']:
        for case in fold['cases']:
            assert fold['held_out_sha256'] not in case['stage_regression']['training_input_sha256']
            assert case['stage_regression']['P']['training_images']==2
            assert set(case['stage_errors'])==set('POCT')
