"""Compare C-stage grouping with the same Mac P/O/T. No timing or accuracy claims."""
import argparse
import hashlib
import json
from pathlib import Path
from lab.core import Engines, PipelineError, fingerprint, organize, preprocess
from lab.experimental_organization import CONFIG, organize_candidate


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('images', nargs='+', type=Path)
    p.add_argument('--output', required=True, type=Path)
    args = p.parse_args()
    if args.output.exists():
        p.error('Output exists; choose a new filename')
    engine = Engines()
    engine.warmup()
    cache = {}

    def translate(segments):
        rows=[]
        for segment in segments:
            text=segment['text']
            if text not in cache:
                try:
                    cache[text]={'status':'SUCCESS','text':engine.translate([{'segment_id':'0','text':text}])[0]['text']}
                except PipelineError as exc:
                    cache[text]={'status':'ERROR','error':str(exc)}
            rows.append({'segment':segment, **cache[text]})
        return {'completion_status': 'ERROR' if any(r['status']=='ERROR' for r in rows) else ('SUCCESS' if rows else 'NO_TEXT'),
                'rows':rows}

    results=[]
    for path in args.images:
        data=path.read_bytes()
        blocks=engine.recognize(preprocess(data))
        candidate=organize_candidate(blocks,lambda s:len(engine.tokenizer(s)['input_ids']))
        row={'image_name':path.name,'input_sha256':hashlib.sha256(data).hexdigest(),'blocks':blocks,
             'baseline':translate(organize(blocks)), 'candidate':translate(candidate['segments']),
             'decisions':candidate['decisions']}
        results.append(row)
        print(path.name, row['baseline']['completion_status'], row['candidate']['completion_status'],
              'groups',len(row['baseline']['rows']),len(row['candidate']['rows']),flush=True)
    result={'scope':'Mac diagnostic only; failures isolated per segment, not production execution; memoized outputs, no timing',
            'model':fingerprint(),'organization':CONFIG,
            'implementation_sha256':hashlib.sha256((Path(__file__).resolve().parents[1]/'lab/experimental_organization.py').read_bytes()).hexdigest(),
            'results':results}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8') as f:
        json.dump(result,f,ensure_ascii=False,indent=2)


if __name__=='__main__':
    main()
