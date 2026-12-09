import hashlib
import pytest
from fastapi.testclient import TestClient
from lab.probe_server import app, MAX_BYTES
from lab.link_probe import estimate_rate


def test_probe_checks_real_bytes_and_limits():
    with TestClient(app) as c:
        data=b'example payload'
        response=c.post('/probe/upload',content=data)
        assert response.json()['received_bytes']==len(data)
        assert response.json()['sha256']==hashlib.sha256(data).hexdigest()
        assert c.post('/probe/upload',content=b'').status_code==422
        assert c.post('/probe/upload',content=b'x'*(MAX_BYTES+1)).status_code==413
        assert c.get('/probe/download',params={'size':MAX_BYTES+1}).status_code==422
        r=c.get('/probe/download',params={'size':1024})
        assert len(r.content)==1024
        assert r.headers['x-payload-sha256']==hashlib.sha256(r.content).hexdigest()
        assert r.headers['cache-control']=='no-store'


def test_rate_units_from_synthetic_known_slope():
    rows=[{'body_bytes':n,'elapsed_ms':10+n/2000} for n in (1024,262144,1048576)]
    result=estimate_rate(rows)
    assert result['application_effective_Bps']==pytest.approx(2000000)
    assert result['intercept_ms']==pytest.approx(10)
    assert result['status']=='ESTIMATED'


def test_uninformative_or_decreasing_latency_does_not_invent_bandwidth():
    for times in [(1,1,1),(3,2,1),(10,100,11)]:
        result=estimate_rate([{'body_bytes':n,'elapsed_ms':t} for n,t in zip((1024,262144,1048576),times)])
        assert result['application_effective_Bps'] is None
        assert result['status']=='UNRESOLVED'


def test_incomplete_measurements_rejected():
    with pytest.raises(ValueError):
        estimate_rate([{'body_bytes':1024,'elapsed_ms':1}])
    with pytest.raises(ValueError):
        estimate_rate([{'body_bytes':n,'elapsed_ms':float('nan')} for n in (1024,262144,1048576)])
