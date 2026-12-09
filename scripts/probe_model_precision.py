"""Four-way weight precision ablation using the UNCHANGED production greedy loop."""
import argparse
import copy
import hashlib
import importlib.metadata
import json
import platform
from pathlib import Path
import onnxruntime as ort
from lab.core import Engines, PipelineError, ROOT, fingerprint
from scripts.download_translation_control import FILES, REVISION, REPOSITORY, verify


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('cases', type=Path, help='JSON list of {id,text}; diagnostic development inputs')
    p.add_argument('--control',type=Path,default=Path('results/fp32-control'))
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    cases=json.loads(args.cases.read_text())
    if not cases or len({c['id'] for c in cases})!=len(cases) or not all(isinstance(c['text'],str) and c['text'].strip() for c in cases):
        p.error('Expected unique case IDs with nonempty text')
    if args.output.exists():
        p.error('Output already exists')
    for name,(size,sha) in FILES.items():
        verify(args.control/name,size,sha)
    # Check all frozen tokenizer/config/quantized files before any comparison.
    manifest=json.loads((ROOT/'models/translation/manifest.json').read_text())
    if manifest['revision']!=REVISION or manifest['repository']!=REPOSITORY:
        raise ValueError('Baseline revision differs from control')
    for item in manifest['files']:
        verify(ROOT/'models/translation'/item['file'],item['size'],item['sha256'])
    base=Engines()
    base.load_translation()
    options=ort.SessionOptions()
    options.intra_op_num_threads=2
    options.inter_op_num_threads=1
    options.graph_optimization_level=ort.GraphOptimizationLevel.ORT_DISABLE_ALL
    options.use_deterministic_compute=True
    enc=ort.InferenceSession(str(args.control/'encoder_model.onnx'),sess_options=options,providers=['CPUExecutionProvider'])
    dec=ort.InferenceSession(str(args.control/'decoder_model.onnx'),sess_options=options,providers=['CPUExecutionProvider'])
    variants={}
    for name,encoder,decoder in [('q_q',base.encoder,base.decoder),('f_f',enc,dec),('f_q',enc,base.decoder),('q_f',base.encoder,dec)]:
        engine=copy.copy(base)
        engine.encoder,engine.decoder=encoder,decoder
        variants[name]=engine
    results=[]
    for case in cases:
        row={'case':case,'variants':{}}
        for name,engine in variants.items():
            try:
                result=engine.translate([{'segment_id':'0','text':case['text']}])[0]['text']
                row['variants'][name]={'status':'SUCCESS','text':result}
            except PipelineError as exc:
                row['variants'][name]={'status':'ERROR','error':str(exc)}
        results.append(row)
        print(json.dumps(row,ensure_ascii=False),flush=True)
    files={x['file']:x['sha256'] for x in manifest['files']}
    result={'scope':'Mac CPU developmental ablation; same tokenizer, greedy decoding, 256/128 limits and disabled graph optimization; not phone accuracy/performance',
            'baseline':fingerprint(), 'control_revision':REVISION,
            'variant_definitions':{'q_q':'quantized encoder + quantized decoder','f_f':'float encoder + float decoder',
                                   'f_q':'float encoder + quantized decoder','q_f':'quantized encoder + float decoder'},
            'weight_sha256':{**{k:v for k,v in files.items() if k.endswith('.onnx')},
                             **{name:sha for name,(size,sha) in FILES.items()}},
            'platform':platform.platform(),'onnxruntime':ort.__version__,
            'sentencepiece':importlib.metadata.version('sentencepiece'),
            'transformers':importlib.metadata.version('transformers'),
            'cases_sha256':hashlib.sha256(args.cases.read_bytes()).hexdigest(),
            'production_core_sha256':hashlib.sha256((ROOT/'lab/core.py').read_bytes()).hexdigest(),
            'results':results}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8') as f:
        json.dump(result,f,ensure_ascii=False,indent=2)


if __name__=='__main__':
    main()
