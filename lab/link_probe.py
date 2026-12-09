"""Measure HTTP application round trips and body-size slopes; never claim pure RTT."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import statistics
import time
import httpx

PROTOCOL = 'photo-lab-link-probe-v1'
SIZES = (1024, 256 * 1024, 1024 * 1024)


def estimate_rate(rows):
    """Fit median request milliseconds vs bytes. Invalid/noisy slopes stay unknown."""
    if {r['body_bytes'] for r in rows}!=set(SIZES) or any(not math.isfinite(r['elapsed_ms']) or r['elapsed_ms']<=0 for r in rows):
        raise ValueError('Expected all probe sizes and finite positive elapsed times')
    medians = [(n, statistics.median(r['elapsed_ms'] for r in rows if r['body_bytes']==n)) for n in SIZES]
    xbar=statistics.mean(x for x,y in medians);ybar=statistics.mean(y for x,y in medians)
    slope=sum((x-xbar)*(y-ybar) for x,y in medians)/sum((x-xbar)**2 for x,y in medians)
    intercept=ybar-slope*xbar
    variance=sum((y-ybar)**2 for x,y in medians)
    residual=sum((y-(intercept+slope*x))**2 for x,y in medians)
    r2=1-residual/variance if variance>0 else 0.
    reason=None
    if not math.isfinite(slope) or slope<=0:
        reason='nonpositive_or_invalid_slope'
    elif r2<.8:
        reason='weak_size_latency_relationship'
    elif intercept<0:
        reason='negative_intercept'
    return {'median_by_size':[{'body_bytes':x,'elapsed_ms':y} for x,y in medians],
            'fit_r2':r2,'intercept_ms':intercept,'slope_ms_per_byte':slope,
            'application_effective_Bps':None if reason else 1000/slope,
            'status':'UNRESOLVED' if reason else 'ESTIMATED','reason':reason}


def collect(url, rounds=5):
    if not 3<=rounds<=20:
        raise ValueError('rounds must be between 3 and 20')
    started=time.perf_counter()
    payload=os.urandom(SIZES[-1])
    digests={n:hashlib.sha256(payload[:n]).hexdigest() for n in SIZES}
    rows=[];pings=[];warmup=[]
    with httpx.Client(base_url=url.rstrip('/'),timeout=15,trust_env=False,
                      follow_redirects=False,headers={'Accept-Encoding':'identity','Cache-Control':'no-store'}) as client:
        def check_ping():
            begin=time.perf_counter();response=client.get('/probe/ping')
            elapsed=(time.perf_counter()-begin)*1000
            response.raise_for_status()
            if response.json().get('protocol')!=PROTOCOL:
                raise ValueError('Probe protocol mismatch')
            return elapsed
        warmup.append({'kind':'ping','elapsed_ms':check_ping()})

        def transfer(direction,n):
            begin=time.perf_counter()
            response=(client.post('/probe/upload',content=payload[:n],headers={'Content-Type':'application/octet-stream'})
                      if direction=='upload' else client.get('/probe/download',params={'size':n}))
            elapsed=(time.perf_counter()-begin)*1000
            response.raise_for_status()
            if direction=='upload':
                ack=response.json()
                valid=ack.get('protocol')==PROTOCOL and ack.get('received_bytes')==n and ack.get('sha256')==digests[n]
            else:
                valid=(response.headers.get('X-Probe-Protocol')==PROTOCOL and len(response.content)==n
                       and hashlib.sha256(response.content).hexdigest()==response.headers.get('X-Payload-SHA256')
                       and response.headers.get('content-encoding','identity')=='identity')
            if not valid:
                raise ValueError('Probe length/hash/encoding mismatch')
            return {'direction':direction,'body_bytes':n,'elapsed_ms':elapsed}

        for direction in ('upload','download'):
            warmup.append(transfer(direction,SIZES[0]))
        for repetition in range(rounds):
            pings.append(check_ping())
            sizes=SIZES if repetition%2==0 else tuple(reversed(SIZES))
            directions=('upload','download') if repetition%2==0 else ('download','upload')
            for n in sizes:
                for direction in directions:
                    rows.append({'repetition':repetition+1,**transfer(direction,n)})
    return {'protocol':PROTOCOL,'recorded_at_utc':datetime.now(timezone.utc).isoformat(),
            'endpoint':url,'rounds':rounds,'connection':'pooled HTTP, warmup excluded from fits',
            'scope':'HTTP application round-trip/throughput estimates; includes server and client overhead, not pure link RTT/capacity',
            'probe_total_ms':(time.perf_counter()-started)*1000,
            'http_ping_median_ms':statistics.median(pings),'http_ping_samples_ms':pings,
            'warmup':warmup,'trials':rows,
            'directions':{d:estimate_rate([r for r in rows if r['direction']==d]) for d in ('upload','download')}}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('url');p.add_argument('--rounds',type=int,default=5)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    if args.output.exists():p.error('Output exists; choose a new path')
    try:
        result={'status':'COMPLETE',**collect(args.url,args.rounds)}
    except (httpx.HTTPError,ValueError) as exc:
        result={'status':'ERROR','endpoint':args.url,'error':str(exc),'estimates':None}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(result if result['status']=='ERROR' else {k:result[k] for k in ('status','probe_total_ms','http_ping_median_ms','directions')},ensure_ascii=False,indent=2))
    if result['status']=='ERROR':raise SystemExit(1)


if __name__=='__main__':main()
