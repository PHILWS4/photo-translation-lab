import copy
import math
import pytest
from lab.scheduling import predict


def profile():
    # Synthetic arithmetic fixture only; never a measured phone/network profile.
    return {'decision_ms':3,'availability':dict(local_ocr=True,local_translation=True,server_ready=True,server_model_match=True),
            'stage_ms':{'client':dict(P=10,O=100,C=1,T=500),'server':dict(P=5,O=50,C=1,T=100)},
            'network':dict(up_Bps=1000000,down_Bps=1000000,rtt_ms=20,queue_ms=7,health_ms=10),
            'payloads':{m:dict(up_bytes=up,down_bytes=1000,codec_ms=2) for m,up in [('S1',2000000),('S2',1000),('S3',1000000)]}}


def test_components_units_and_correct_s0_s2_comparison():
    p=profile();before=copy.deepcopy(p);r=predict(p)
    s0,s1,s2,s3=r['candidates']
    assert s0['predicted_ms']==614
    assert s2['predicted_ms']==255  # 211 compute + 1 up + 1 down + 20 RTT + 7 queue + 2 codec + 10 health + 3 decision.
    assert s1['components']['upload_ms']==2000
    assert s3['components']['upload_ms']==1000
    assert r['selected']=='S2' and p==before


def test_rtt_and_probe_cost_can_reverse_selection():
    p=profile();p['network']['rtt_ms']=1000
    assert predict(p)['selected']=='S0'
    p=profile();p['network']['health_ms']=1000
    assert predict(p)['selected']=='S0'


def test_offline_does_not_require_remote_estimates():
    p=profile();p['availability']['server_ready']=False;p['network']=None;p['payloads']={}
    del p['stage_ms']['server']
    assert predict(p)['selected']=='S0'
    p['availability']['local_translation']=False
    assert predict(p)['status']=='NO_FEASIBLE_PLAN'


def test_missing_local_translation_still_allows_s2():
    p=profile();p['availability']['local_translation']=False
    assert predict(p)['selected']=='S2'
    p['availability']['local_ocr']=False
    assert {c['mode'] for c in predict(p)['candidates'] if c['feasible']}=={'S1','S3'}


def test_model_mismatch_and_missing_estimates_never_default_to_zero():
    p=profile();p['availability']['server_model_match']=False
    assert predict(p)['selected']=='S0'
    p=profile();del p['payloads']['S2']
    s2=predict(p)['candidates'][2]
    assert not s2['feasible'] and s2['predicted_ms'] is None


@pytest.mark.parametrize('bad',[0,-1,math.nan,math.inf,True])
def test_invalid_bandwidth_rejected(bad):
    p=profile();p['network']['up_Bps']=bad
    with pytest.raises(ValueError):predict(p)
