import json
from pathlib import Path
import pytest
import scripts.build_auto_profile as exporter

@pytest.fixture
def source(tmp_path,monkeypatch):
    rows=[]
    state=dict(thermal_state=0,application_state=0,low_power_mode=False)
    for sid,n in [('a',1),('b',3)]:
        for mode in ['S0','S1','S2','S3']:
            for _ in range(n):
                remote=mode!='S0';value=10 if sid=='a' else 30
                m=dict(device_hardware='test',duration_ms=value+ (50 if remote else 0),request_ms=50 if remote else 0,trace=[dict(location='server',duration_ms=35)] if remote else [],health_check_ms=5 if remote else 0,input_bytes=100)
                rows.append(dict(phase='pilot',sample_id=sid,mode=mode,outcome='SUCCESS',before=state,after=state,measurement=m))
    monkeypatch.setattr(exporter,'summarize',lambda _:dict(phase='pilot',input_sha256={'a':'a','b':'b'},batch_id='test',raw_trials_sha256='raw',metadata={'environment':'test','server_model':{}}))
    (tmp_path/'trials.jsonl').write_text('\n'.join(json.dumps(r) for r in rows))
    return tmp_path,rows

def test_image_equal_weight_and_no_http_double_count(source):
    path,rows=source
    result=exporter.build(path)
    assert result['source_phase']=='pilot'
    assert result['plans']['S1']==dict(outside_http_ms=20,server_ms=35,request_residual_ms=15,reference_health_ms=5)
    assert result['plans']['S0']['outside_http_ms']==20
    warm=json.loads(json.dumps(rows[0]));warm['phase']='warmup';warm['measurement']['duration_ms']=100000
    with (path/'trials.jsonl').open('a') as f:f.write('\n'+json.dumps(warm))
    assert exporter.build(path)==result

@pytest.mark.parametrize('kind',['failed','thermal','nan','negative'])
def test_bad_calibration_is_rejected(source,kind):
    path,rows=source
    if kind=='failed':rows[0]['outcome']='ERROR'
    if kind=='thermal':rows[0]['after']['thermal_state']=1
    if kind=='nan':rows[0]['measurement']['duration_ms']=float('nan')
    if kind=='negative':rows[1]['measurement']['request_ms']=10000
    (path/'trials.jsonl').write_text('\n'.join(json.dumps(r) for r in rows))
    with pytest.raises(ValueError):exporter.build(path)
