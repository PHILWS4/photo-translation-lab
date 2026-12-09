import copy
import math
import pytest
from lab.content_features import VERSION, NAMES, nearest, vector, load_features


def feature(sha, brightness):
    return dict(version=VERSION,input_sha256=sha,input_bytes=100,oriented_width=100,oriented_height=100,
                luma_mean=brightness,luma_stddev=.1,dark_fraction=.2,entropy_bits_16bins=1,
                horizontal_edge_mean=.1,vertical_edge_mean=.1)


def test_scaling_uses_only_training_support_and_ignores_extra_features():
    support=[dict(input_sha256=s,input_bytes=100) for s in ('a','b')]
    f={'a':feature('a',.4),'b':feature('b',.6),'held-out':feature('held-out',.9)}
    chosen,d=nearest(support,f,f['held-out'])
    i=NAMES.index('luma_mean')
    assert chosen['input_sha256']=='b'
    assert math.isclose(d['training_mean'][i],.5) and math.isclose(d['training_std'][i],.1)
    assert 'luma_mean' in d['outside_training_features'] and 'log_bytes' in d['constant_training_features']
    f['unrelated']=feature('unrelated',1)
    assert nearest(support,f,f['held-out'])==(chosen,d)


def test_constant_features_and_ties_are_deterministic():
    f={'a':feature('a',.5),'b':feature('b',.5)}
    support=[dict(input_sha256=s,input_bytes=100) for s in ('b','a')]
    chosen,d=nearest(support,f,feature('q',.9))
    assert chosen['input_sha256']=='a' and d['squared_distance']==0
    assert len(d['constant_training_features'])==len(NAMES)


def test_missing_version_invalid_range_hash_and_bytes_rejected():
    for key,value in [('version','wrong'),('input_bytes',0),('luma_mean',float('nan')),('dark_fraction',1.1),('entropy_bits_16bins',5)]:
        f=feature('a',.5);f[key]=value
        with pytest.raises(ValueError):vector(f)
    f=feature('a',.5)
    for index in ({},{'a':feature('b',.5)},{'a':{**f,'input_bytes':101}}):
        with pytest.raises(ValueError):nearest([dict(input_sha256='a',input_bytes=100)],index,f)
    with pytest.raises(ValueError):load_features({'version':VERSION,'features':[f,copy.deepcopy(f)]})
