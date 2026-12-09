"""Separate diagnostic HTTP service; no models, inference routes or saved payloads."""
import hashlib
import os
from fastapi import FastAPI, HTTPException, Query, Request, Response

PROTOCOL = 'photo-lab-link-probe-v1'
MAX_BYTES = 1024 * 1024
PAYLOAD = os.urandom(MAX_BYTES)
SIZES = (1024, 256 * 1024, MAX_BYTES)
DIGESTS = {n: hashlib.sha256(PAYLOAD[:n]).hexdigest() for n in SIZES}
app = FastAPI(title='Photo Lab diagnostic link probe', version='1.0.0')


@app.get('/probe/ping')
def ping():
    return {'protocol': PROTOCOL, 'max_bytes': MAX_BYTES, 'sizes': SIZES}


@app.get('/probe/download')
def download(size: int = Query(...)):
    if size not in SIZES:
        raise HTTPException(422, 'Unsupported probe size')
    return Response(PAYLOAD[:size], media_type='application/octet-stream',
                    headers={'Cache-Control':'no-store','X-Payload-SHA256':DIGESTS[size],
                             'X-Probe-Protocol':PROTOCOL})


@app.post('/probe/upload')
async def upload(request: Request):
    count, digest = 0, hashlib.sha256()
    async for chunk in request.stream():
        count += len(chunk)
        if count > MAX_BYTES:
            raise HTTPException(413, 'Probe payload too large')
        digest.update(chunk)
    if count == 0:
        raise HTTPException(422, 'Empty probe')
    return {'protocol':PROTOCOL,'received_bytes':count,'sha256':digest.hexdigest()}
