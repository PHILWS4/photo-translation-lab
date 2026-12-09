"""Experimental pre-OCR per-stage ridge regression, fixed before holdout evaluation."""
import math
from statistics import median
import numpy as np
from .content_features import vector
from .scheduling import nonnegative

VERSION = 'stage-log-ridge-v1'
RIDGE = 10.0  # Mean squared log1p loss + RIDGE * squared coefficients; no search.
COLUMNS = {'P': ('log_bytes','log_pixels'),
           'O': ('log_resized_pixels','dark_fraction','horizontal_edge_mean','vertical_edge_mean'),
           'T': ('log_resized_pixels','dark_fraction','entropy_bits_16bins','horizontal_edge_mean','vertical_edge_mean')}


def available_features(f):
    vector(f)  # Reject version/range/NaN mismatches before deriving features.
    w,h=f['oriented_width'],f['oriented_height']
    scale=min(1.,1600/max(w,h))
    return {**f,'log_bytes':math.log(f['input_bytes']),'log_pixels':math.log(w)+math.log(h),
            'log_resized_pixels':math.log(w)+math.log(h)+2*math.log(scale)}


def regression(x, y, query):
    """Train-only normalization and range. Intercept unpenalized; zero-variance inputs ignored."""
    x=np.asarray(x,dtype=float); y=np.asarray(y,dtype=float); query=np.asarray(query,dtype=float)
    if x.ndim!=2 or x.shape[0]==0 or y.shape!=(x.shape[0],) or query.shape!=(x.shape[1],):
        raise ValueError('Invalid regression shapes')
    if not all(np.isfinite(v).all() for v in (x,y,query)) or np.any(y<0):
        raise ValueError('Invalid regression values')
    mean=x.mean(axis=0);std=x.std(axis=0);active=std>1e-12
    safe=np.where(active,std,1.)
    z=np.where(active,(x-mean)/safe,0.)
    q=np.where(active,(query-mean)/safe,0.)
    target=np.log1p(y);intercept=target.mean()
    weights=np.linalg.solve(z.T@z/len(y)+RIDGE*np.eye(x.shape[1]),z.T@(target-intercept)/len(y))
    raw=float(intercept+q@weights)
    lower=float(target.min());upper=float(target.max());bounded=min(upper,max(lower,raw))
    return math.expm1(bounded), {'ridge':RIDGE,'training_images':len(y),'mean':mean.tolist(),'std':std.tolist(),
        'coefficients':weights.tolist(),'log_intercept':float(intercept),'raw_log_prediction':raw,
        'prediction_clipped_to_training_range':raw!=bounded,
        'outside_feature_indices':np.flatnonzero((query<x.min(axis=0))|(query>x.max(axis=0))).tolist(),
        'constant_feature_indices':np.flatnonzero(~active).tolist()}


def predict_stages(support, features, query):
    if not support:raise ValueError('No training evidence')
    q=available_features(query);training=[]
    for image in support:
        sha=image['input_sha256']
        if sha not in features or features[sha]['input_sha256']!=sha or features[sha]['input_bytes']!=image['input_bytes']:
            raise ValueError('Training feature identity mismatch')
        training.append(available_features(features[sha]))
        for s in 'POCT':nonnegative(image['stage_ms'][s],s)
    predictions={'C':median(image['stage_ms']['C'] for image in support)}
    diagnostics={'version':VERSION,'C':{'method':'image_median'},'training_input_sha256':[x['input_sha256'] for x in support]}
    for stage,columns in COLUMNS.items():
        value,info=regression([[f[k] for k in columns] for f in training],
                              [image['stage_ms'][stage] for image in support],[q[k] for k in columns])
        predictions[stage]=value;diagnostics[stage]={**info,'feature_names':list(columns)}
    return predictions,diagnostics
