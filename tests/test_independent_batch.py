import copy
import json

from PIL import Image
import pytest

from scripts.prepare_independent_batch import digest, prepare, validate_manifest


@pytest.fixture
def dataset(tmp_path):
    images = tmp_path / "images"
    images.mkdir()
    rows = []
    for sid, color, role in [("new1", "red", "calibration"), ("new2", "blue", "evaluation")]:
        file = images / (sid + ".jpg")
        Image.new("RGB", (12, 8), color).save(file)
        data = file.read_bytes()
        rows.append(dict(id=sid, role=role, scene_group=sid, sha256=digest(data),
                         input_bytes=len(data), width=12, height=8, source_page="https://example.org/" + sid))
    value = dict(schema="independent-images-v1", dataset_id="test-only",
                 excluded_historical_sha256=["0" * 64], excluded_historical_source_pages=["https://example.org/old"], samples=rows)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(value))
    manifest.with_suffix(".sha256").write_text(digest(manifest.read_bytes()))
    return manifest, images, value


def run_packet(dataset, tmp_path, **options):
    manifest, images, _ = dataset
    return prepare(manifest, images, tmp_path / "packet", role=options.pop("role", "calibration"),
                   server="http://127.0.0.1:8765", batch_id="unit-test", **options)


def test_packet_contains_only_requested_split(dataset, tmp_path):
    result = run_packet(dataset, tmp_path)
    assert result["formal_trials"] == 40
    assert result["warmup_trials"] == 4
    packet = tmp_path / "packet"
    assert (packet / "new1.bin").read_bytes() == (dataset[1] / "new1.jpg").read_bytes()
    assert not (packet / "new2.bin").exists()
    assert digest((packet / "config.json").read_bytes()) == result["config_sha256"]
    with pytest.raises(ValueError, match="Output exists"):
        run_packet(dataset, tmp_path)


def test_group_leakage_and_historical_reuse_rejected(dataset):
    value = copy.deepcopy(dataset[2])
    value["samples"][1]["scene_group"] = value["samples"][0]["scene_group"]
    with pytest.raises(ValueError, match="crosses"):
        validate_manifest(value)
    value = copy.deepcopy(dataset[2])
    value["samples"][0]["source_page"] = value["excluded_historical_source_pages"][0]
    with pytest.raises(ValueError, match="Historical source"):
        validate_manifest(value)
    value["samples"][0]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="historical input"):
        validate_manifest(value)


def test_duplicate_bytes_rejected(dataset):
    value = copy.deepcopy(dataset[2])
    value["samples"][1]["sha256"] = value["samples"][0]["sha256"]
    with pytest.raises(ValueError, match="duplicate"):
        validate_manifest(value)


def test_manifest_or_input_tampering_leaves_no_packet(dataset, tmp_path):
    manifest, images, _ = dataset
    original = manifest.read_bytes()
    manifest.write_bytes(original + b" ")
    with pytest.raises(ValueError, match="seal"):
        run_packet(dataset, tmp_path)
    manifest.write_bytes(original)
    (images / "new1.jpg").write_bytes(b"changed")
    with pytest.raises(ValueError, match="Input bytes changed"):
        run_packet(dataset, tmp_path)
    assert not (tmp_path / "packet").exists()


def test_evaluation_needs_matching_frozen_artifact(dataset, tmp_path):
    with pytest.raises(ValueError, match="Evaluation is sealed"):
        run_packet(dataset, tmp_path, role="evaluation")
    artifact = tmp_path / "policy.json"
    artifact.write_text('{"method":"test-only"}')
    freeze = tmp_path / "freeze.json"
    value = dict(dataset_sha256=digest(dataset[0].read_bytes()), method="test-only",
                 artifact="policy.json", artifact_sha256=digest(artifact.read_bytes()))
    freeze.write_text(json.dumps(value))
    artifact.write_text("changed")
    with pytest.raises(ValueError, match="artifact changed"):
        run_packet(dataset, tmp_path, role="evaluation", policy_freeze=freeze)
    artifact.write_text('{"method":"test-only"}')
    value["dataset_sha256"] = "0" * 64
    freeze.write_text(json.dumps(value))
    with pytest.raises(ValueError, match="another dataset"):
        run_packet(dataset, tmp_path, role="evaluation", policy_freeze=freeze)
    value["dataset_sha256"] = digest(dataset[0].read_bytes())
    freeze.write_text(json.dumps(value))
    result = run_packet(dataset, tmp_path, role="evaluation", policy_freeze=freeze)
    assert result["policy_freeze"]["freeze_sha256"] == digest(freeze.read_bytes())
    assert (tmp_path / "packet" / "new2.bin").exists()
    assert not (tmp_path / "packet" / "new1.bin").exists()


def test_pause_is_bounded_and_recorded(dataset, tmp_path):
    for pause in [-1, 31, float("nan"), float("inf")]:
        with pytest.raises(ValueError, match="pause_seconds"):
            run_packet(dataset, tmp_path, pause_seconds=pause)
        assert not (tmp_path / "packet").exists()
    run_packet(dataset, tmp_path, pause_seconds=15)
    assert json.loads((tmp_path / "packet/config.json").read_text())["pause_seconds"] == 15
