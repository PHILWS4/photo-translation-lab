import math
import numpy as np
import pytest
from lab.stage_prediction import regression


def test_matches_hand_solved_regularized_fit():
    value,d=regression([[0],[2]],[math.expm1(1),math.expm1(3)],[1])
    assert math.isclose(d['coefficients'][0],1/11)
    assert math.isclose(value,math.expm1(2))
    assert d['mean']==[1] and d['std']==[1]


def test_extrapolation_is_flagged_and_bounded_using_train_only():
    value,d=regression([[0],[2]],[1,100],[100000])
    assert math.isclose(value,100) and d['prediction_clipped_to_training_range']
    assert d['outside_feature_indices']==[0] and d['mean']==[1]


def test_constant_and_single_image_are_finite():
    value,d=regression([[1,1]],[0],[8,10])
    assert value==0 and d['constant_feature_indices']==[0,1]
    assert np.isfinite(d['coefficients']).all()


@pytest.mark.parametrize('x,y,q',[([],[],[1]),([[1]],[-1],[1]),([[float('nan')]],[1],[1]),([[1]],[1],[1,2])])
def test_invalid_evidence_rejected(x,y,q):
    with pytest.raises(ValueError):regression(x,y,q)
