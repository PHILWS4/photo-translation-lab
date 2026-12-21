"""Warm Windows loopback only. Independent of the phone's priors and logs."""
import hashlib
import json
import random
from statistics import median
from time import perf_counter

from lab.client import Client, MODES
from lab.core import ROOT, fingerprint


def sha(data):
    return hashlib.sha256(data).hexdigest()


def elapsed(start):
    return (perf_counter() - start) * 1000


def health(client):
    start = perf_counter()
    response = client.http.get(client.url + "/health", timeout=5)
    response.raise_for_status()
    info = response.json()
    if info["status"] != "ready" or info["model"] != fingerprint():
        raise ValueError("incompatible server")
    return elapsed(start)


def predict(plans, probes, cost):
    result = {"S0": plans["S0"][0] + cost}
    if len(probes) == 3:
        h = median(probes)
        for mode in MODES[1:]:
            outside, server, residual, reference = plans[mode]
            result[mode] = outside + server + residual * h / reference + h + cost
    return result


def trial(client, data, requested, plans):
    start = perf_counter()
    meta = dict(requested=requested, probes=[], decision_ms=0, health_ms=0)
    mode = requested
    try:
        if requested == "AUTO":
            try:
                for _ in range(3):
                    meta["probes"].append(health(client))
            except Exception as exc:
                meta["probe_error"] = type(exc).__name__
            scores = predict(plans, meta["probes"], elapsed(start))
            mode = min(scores, key=lambda m: (scores[m], m))
            meta.update(scores=scores, decision_ms=elapsed(start))
        if mode != "S0":
            meta["health_ms"] = health(client)
        result = client.run_bytes(data, mode, persist=False)
        total = elapsed(start)
        if result["status"] == "SUCCESS":
            output = [[x["text"] for x in result[k]] for k in ("segments", "translations")]
            meta["output_sha256"] = sha(json.dumps(output).encode())
        for key in ("blocks", "segments", "translations", "host"):
            result.pop(key, None)
        return dict(result, **meta, total_ms=total)
    except Exception as exc:
        return dict(meta, mode=mode, status="ERROR", error=str(exc), total_ms=elapsed(start))


def main():
    root = ROOT / "results/desktop-auto"
    inputs = [root / ("ind26-" + key + ".jpg") for key in ("n06", "n18", "n03")]
    manifest = ROOT / "docs/datasets/independent-20261206.json"
    raw = manifest.read_bytes().replace(b"\r\n", b"\n")
    assert sha(raw) == manifest.with_suffix(".sha256").read_text().split()[0]
    hashes = {x["id"]: x["sha256"] for x in json.loads(raw)["samples"] if x["role"] == "calibration"}
    for path in inputs:
        assert sha(path.read_bytes()) == hashes[path.stem]
    out = root / "run"
    out.mkdir()
    client = Client()
    rng = random.Random(42)
    plans = {}
    samples = [ROOT / "data/samples" / name for name in ("hello.png", "menu.png")]

    def run(path, phase, repeat, requested):
        data = path.read_bytes()
        row = trial(client, data, requested, plans)
        row.update(image=path.stem, phase=phase, repeat=repeat, sha256=sha(data))
        with (out / "trials.jsonl").open("a", encoding="utf8") as f:
            print(json.dumps(row), file=f)
        print(phase, path.stem, repeat, requested, row["mode"], row["status"], round(row["total_ms"]), flush=True)
        return row

    try:
        client.engines.warmup()
        health(client)
        for mode in MODES:
            parts = []
            for sample in samples:
                r = run(sample, "calibration", 0, mode)
                if r["status"] != "SUCCESS":
                    raise RuntimeError(r.get("error"))
                server = sum(x["duration_ms"] for x in r["trace"] if x["location"] == "server")
                values = [r["duration_ms"]-r["request_ms"], server, r["request_ms"]-server, r["health_ms"]]
                if min(values) < 0:
                    raise ValueError(values)
                parts.append(values)
            plans[mode] = list(map(median, zip(*parts)))
        modes = MODES + ["AUTO"]
        order = [(p.stem, n, rng.sample(modes, 5)) for p in inputs for n in range(1, 4)]
        (out / "frozen.json").write_text(json.dumps(dict(plans=plans, order=order, model=fingerprint()), indent=2))
        for mode in modes:
            run(samples[0], "warmup", 0, mode)
        for key, n, group in order:
            for mode in group:
                run(root / (key + ".jpg"), "formal", n, mode)
    finally:
        client.close()


if __name__ == "__main__":
    main()
