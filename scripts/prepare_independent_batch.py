"""Prepare an iOS batch from a sealed split; never mix held-out and calibration images."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import tempfile
from urllib.parse import urlparse

from PIL import Image


def digest(data):
    return hashlib.sha256(data).hexdigest()


def validate_manifest(manifest):
    if manifest.get("schema") != "independent-images-v1":
        raise ValueError("Unsupported dataset schema")
    old = set(manifest["excluded_historical_sha256"])
    old_pages = set(manifest["excluded_historical_source_pages"])
    if not old or not old_pages:
        raise ValueError("Historical exclusion list is required")
    seen_ids, seen_hashes, groups = set(), set(), {}
    counts = {"calibration": 0, "evaluation": 0}
    for row in manifest["samples"]:
        sid, sha, role = row["id"], row["sha256"], row["role"]
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", sid) or sid in seen_ids:
            raise ValueError("Unsafe or duplicate sample ID")
        if not re.fullmatch(r"[0-9a-f]{64}", sha) or sha in seen_hashes or sha in old:
            raise ValueError("Invalid, duplicate, or historical input hash")
        if row["source_page"] in old_pages:
            raise ValueError("Historical source reused")
        if role not in counts or not row["scene_group"]:
            raise ValueError("Invalid split role or missing scene group")
        group = row["scene_group"]
        if group in groups and groups[group] != role:
            raise ValueError("Related scene crosses calibration/evaluation split")
        groups[group] = role
        seen_ids.add(sid)
        seen_hashes.add(sha)
        counts[role] += 1
    if any(not 1 <= n <= 10 for n in counts.values()):
        raise ValueError("Each split must contain 1–10 images for the iOS runner")


def prepare(manifest_path, image_dir, output, *, role, server, batch_id,
            phase="formal", repeats=10, seed=6122026, policy_freeze=None, pause_seconds=2):
    manifest_path, image_dir, output = map(Path, (manifest_path, image_dir, output))
    raw = manifest_path.read_bytes()
    manifest_sha = digest(raw)
    seal = manifest_path.with_suffix(".sha256").read_text().split()[0]
    if seal != manifest_sha:
        raise ValueError("Dataset manifest seal mismatch")
    manifest = json.loads(raw)
    validate_manifest(manifest)
    if role not in {"calibration", "evaluation"}:
        raise ValueError("Unknown dataset role")
    freeze_record = None
    if role == "evaluation":
        if policy_freeze is None:
            raise ValueError("Evaluation is sealed: freeze the prediction policy first")
        freeze_path = Path(policy_freeze)
        freeze_raw = freeze_path.read_bytes()
        freeze_record = json.loads(freeze_raw)
        if freeze_record.get("dataset_sha256") != manifest_sha or not freeze_record.get("method"):
            raise ValueError("Policy freeze belongs to another dataset or lacks a method")
        artifact = Path(freeze_record["artifact"])
        if not artifact.is_absolute():
            artifact = freeze_path.parent / artifact
        if digest(artifact.read_bytes()) != freeze_record["artifact_sha256"]:
            raise ValueError("Frozen policy artifact changed")
        freeze_record = {**freeze_record, "freeze_sha256": digest(freeze_raw)}
    parsed = urlparse(server)
    if parsed.scheme != "http" or not parsed.hostname or not parsed.port or parsed.path not in ("", "/") or parsed.query or parsed.fragment or parsed.username or parsed.password:
        raise ValueError("Use an explicit local HTTP server address with port")
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", batch_id):
        raise ValueError("Unsafe batch ID")
    if phase not in {"pilot", "formal"} or not 1 <= repeats <= 20:
        raise ValueError("Invalid phase or repeats")
    if not math.isfinite(pause_seconds) or not 0 <= pause_seconds <= 30:
        raise ValueError("pause_seconds must be finite and within 0–30")
    if output.exists():
        raise ValueError("Output exists; use a new batch ID/directory")
    samples, inputs = [], []
    for row in manifest["samples"]:
        if row["role"] != role:
            continue
        source = image_dir / (row["id"] + ".jpg")
        data = source.read_bytes()
        if digest(data) != row["sha256"] or len(data) != row["input_bytes"]:
            raise ValueError(f"Input bytes changed: {row['id']}")
        with Image.open(source) as image:
            if image.format not in {"JPEG", "PNG"} or image.size != (row["width"], row["height"]):
                raise ValueError(f"Unexpected input format/size: {row['id']}")
            if len(data) > 12 * 1024 * 1024 or image.width * image.height > 20_000_000:
                raise ValueError("Input exceeds app limits")
            image.load()
        samples.append({"id": row["id"], "file": row["id"] + ".bin", "sha256": row["sha256"]})
        inputs.append(data)
    config = dict(batch_id=batch_id, phase=phase, server=server.rstrip("/"),
                  repeats=repeats, warmup_rounds=1, seed=seed, pause_seconds=pause_seconds,
                  samples=samples)
    provenance = dict(dataset_id=manifest["dataset_id"], dataset_sha256=manifest_sha,
                      role=role, policy_freeze=freeze_record,
                      config_sha256=None, formal_trials=len(samples) * 4 * repeats if phase == "formal" else 0,
                      pilot_trials=len(samples) * 4 * repeats if phase == "pilot" else 0,
                      warmup_trials=len(samples) * 4)
    config_bytes = (json.dumps(config, ensure_ascii=False, indent=2) + "\n").encode()
    provenance["config_sha256"] = digest(config_bytes)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".prepare-batch-") as temp:
        folder = Path(temp) / "packet"
        folder.mkdir()
        for sample, data in zip(samples, inputs):
            (folder / sample["file"]).write_bytes(data)
        (folder / "config.json").write_bytes(config_bytes)
        (folder / "provenance.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + "\n")
        # Refuse to merge with an existing packet; preparation never changes source images.
        if output.exists():
            raise ValueError("Output appeared during preparation")
        shutil.move(str(folder), str(output))
    return provenance


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--images", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--role", choices=["calibration", "evaluation"], default="calibration")
    p.add_argument("--server", required=True)
    p.add_argument("--batch-id", required=True)
    p.add_argument("--phase", choices=["pilot", "formal"], default="formal")
    p.add_argument("--repeats", type=int, default=10)
    p.add_argument("--seed", type=int, default=6122026)
    p.add_argument("--pause-seconds", type=float, default=2)
    p.add_argument("--policy-freeze", type=Path)
    a = p.parse_args()
    if not 0 <= a.seed <= 2**64 - 1:
        p.error("seed must fit UInt64")
    result = prepare(a.manifest, a.images, a.output, role=a.role, server=a.server,
                     batch_id=a.batch_id, phase=a.phase, repeats=a.repeats,
                     seed=a.seed, policy_freeze=a.policy_freeze, pause_seconds=a.pause_seconds)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
