import hashlib
import json

import pytest
from fastapi.testclient import TestClient

from lab.core import ROOT, fingerprint
from scripts.auto_fault_server import model_mismatch, post_failure


def test_build8_fingerprints():
    profile = (ROOT / "ios/PhotoTranslationLab/auto-profile.json").read_bytes()
    evidence = ROOT / "docs/validation/ios-build8-auto-basic-20261209.json"
    assert hashlib.sha256(profile).hexdigest() == json.loads(evidence.read_bytes())["profile_sha256"]
    assert fingerprint() == json.loads(profile)["model"]


@pytest.mark.parametrize("server", [post_failure, model_mismatch])
def test_fault_boundary(server):
    # Three AUTO probes plus the pipeline's own preflight must stay consistent.
    with TestClient(server) as client:
        expected = fingerprint()
        if server is model_mismatch:
            expected["ocr_manifest_sha256"] = "0" * 64
        for _ in range(4):
            response = client.get("/health")
            assert response.status_code == 200
            assert response.json()["model"] == expected
        for path in ("/v1/image", "/v1/translate"):
            response = client.post(path, content=b"invalid payload")
            assert response.status_code == 503
            assert response.json()["detail"] == "AUTO_TEST_POST_REJECTED"
    assert fingerprint() == json.loads((ROOT / "ios/PhotoTranslationLab/auto-profile.json").read_bytes())["model"]
