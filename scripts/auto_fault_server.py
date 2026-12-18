"""Isolated AUTO fault fixtures. Never mount these on the benchmark server."""
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from lab.server import health, lifespan


def fixture(*, mismatch: bool) -> FastAPI:
    server = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)

    @server.get("/health")
    def check():
        result = health()
        if mismatch:
            result["model"] = {**result["model"], "ocr_manifest_sha256": "0" * 64}
        return result

    @server.post("/v1/image")
    @server.post("/v1/translate")
    def reject():
        # Do not parse or store the uploaded sample.
        return JSONResponse({"detail": "AUTO_TEST_POST_REJECTED"}, status_code=503)

    return server


post_failure = fixture(mismatch=False)
model_mismatch = fixture(mismatch=True)
