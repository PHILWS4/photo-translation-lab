"""Reproduce sealed Commons input bytes; never silently accept a changed source file."""
import argparse
import json
from pathlib import Path
import time
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from scripts.prepare_independent_batch import digest, validate_manifest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--role", choices=["calibration", "evaluation", "all"], default="calibration")
    a = p.parse_args()
    raw = a.manifest.read_bytes()
    if digest(raw) != a.manifest.with_suffix(".sha256").read_text().split()[0]:
        p.error("Dataset manifest seal mismatch")
    manifest = json.loads(raw)
    validate_manifest(manifest)
    a.output.mkdir(parents=True, exist_ok=True)
    for row in manifest["samples"]:
        if a.role != "all" and row["role"] != a.role:
            continue
        path = a.output / (row["id"] + ".jpg")
        if path.exists():
            if digest(path.read_bytes()) != row["sha256"]:
                raise ValueError(f"Existing input changed; refusing overwrite: {path}")
            print(f"Verified existing {row['id']}", flush=True)
            continue
        url = urlparse(row["download_url"])
        if url.scheme != "https" or url.hostname not in {"thumb.wikimedia.org", "upload.wikimedia.org"}:
            raise ValueError("Expected an HTTPS Wikimedia image URL")
        request = Request(row["download_url"], headers={"User-Agent": "PhotoTranslationLab/0.3 (course reproducibility)"})
        # Stop on errors/rate limits. Do not retry, switch image variants, or weaken the seal.
        with urlopen(request, timeout=30) as response:
            data = response.read(12 * 1024 * 1024 + 1)
        if len(data) != row["input_bytes"] or digest(data) != row["sha256"]:
            raise ValueError(f"Remote bytes changed: {row['id']}; do not replace the frozen input")
        with path.open("xb") as output:
            output.write(data)
        print(f"Downloaded and verified {row['id']}", flush=True)
        time.sleep(2)


if __name__ == "__main__":
    main()
