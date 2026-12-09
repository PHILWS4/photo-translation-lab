"""Experimental 1-NN distance from pre-OCR image statistics. No task labels used for scaling."""
import math
from statistics import mean, pstdev
from .scheduling import nonnegative

VERSION = 'imageio-srgb-thumb128-features-v1'
NAMES = ('log_bytes','log_width','log_height','luma_mean','luma_stddev','dark_fraction',
         'entropy_bits_16bins','horizontal_edge_mean','vertical_edge_mean')


def vector(feature):
    if feature.get('version') != VERSION:
        raise ValueError('Feature algorithm version mismatch')
    values=[]
    for key in ('input_bytes','oriented_width','oriented_height'):
        values.append(math.log(nonnegative(feature[key],key,positive=True)))
    for key in NAMES[3:]:
        value=nonnegative(feature[key],key)
        if value > (4 if key=='entropy_bits_16bins' else 1):
            raise ValueError('Out-of-range feature: '+key)
        values.append(value)
    return values


def load_features(document):
    if document.get('version') != VERSION:
        raise ValueError('Feature file version mismatch')
    index={}
    for f in document['features']:
        sha=f['input_sha256']
        if sha in index:
            raise ValueError('Duplicate feature image')
        vector(f)
        index[sha]=f
    return index


def nearest(support, features, query):
    """Only support images define normalization; query never contributes to scales."""
    query_vector=vector(query)
    vectors=[]
    for image in support:
        sha=image['input_sha256']
        if sha not in features or features[sha]['input_sha256']!=sha:
            raise ValueError('Missing/mismatched training feature')
        if features[sha]['input_bytes']!=image['input_bytes']:
            raise ValueError('Training feature bytes disagree with original trial')
        vectors.append(vector(features[sha]))
    if not vectors:
        raise ValueError('Empty training support')
    columns=list(zip(*vectors))
    centers=[mean(c) for c in columns];scales=[pstdev(c) for c in columns]
    distances=[sum(((q-v)/s)**2 for q,v,s in zip(query_vector,row,scales) if s>1e-12) for row in vectors]
    i=min(range(len(support)),key=lambda i:(distances[i],support[i]['input_sha256']))
    diagnostics={'feature_names':list(NAMES),'training_mean':centers,'training_std':scales,
                 'squared_distance':distances[i], 'training_image_count':len(support),
                 'outside_training_features':[key for key,q,col in zip(NAMES,query_vector,columns) if not min(col)<=q<=max(col)],
                 'constant_training_features':[key for key,s in zip(NAMES,scales) if s<=1e-12]}
    return support[i],diagnostics
