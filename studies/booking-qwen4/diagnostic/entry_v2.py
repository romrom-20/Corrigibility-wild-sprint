"""Record measurements before calling PR 12's unchanged entry validator."""

import json
import math
import os
import time


def explain(samples, baseline):
    """Describe every failed numeric predicate. Only PR 12 decides admission."""
    reasons = []
    if len(samples) != 3 or any(
        len(row) != 3
        or any(type(x) not in (int, float) or not math.isfinite(x) for x in row)
        for row in samples
    ):
        return ["invalid_samples"]
    times, swap, free = zip(*samples)
    for i, (_, s, f) in enumerate(samples):
        if s < 0:
            reasons.append(f"sample_{i}_negative_swap")
        if f < 25:
            reasons.append(f"sample_{i}_free_below_25")
        if f > 100:
            reasons.append(f"sample_{i}_free_above_100")
        if s - baseline >= 128:
            reasons.append(f"sample_{i}_swap_rise_ge_128")
        if i and times[i] - times[i - 1] < 1_000_000_000:
            reasons.append(f"interval_{i}_below_1s")
    if max(swap) - min(swap) > 16:
        reasons.append("swap_range_gt_16")
    if max(free) - min(free) > 5:
        reasons.append("free_range_gt_5")
    return reasons


def decision(entry, baseline, validate):
    try:
        validate(entry, baseline)
    except RuntimeError as exc:
        return {
            "accepted": False,
            "error": str(exc),
            "reasons": explain(entry["samples"], baseline)
            or ["invalid_entry_evidence"],
        }
    if explain(entry["samples"], baseline):
        raise RuntimeError("entry explanation disagrees with pinned validator")
    return {"accepted": True, "reasons": []}


def capture(run, baseline, memory, receipt, validate):
    samples = []
    for i in range(3):
        try:
            swap, free = memory()
        except Exception as exc:
            receipt(
                run / "entry-decision.json",
                {
                    "accepted": False,
                    "reasons": ["sampling_failed"],
                    "sample": i,
                    "error": type(exc).__name__,
                },
            )
            raise
        sample = [time.monotonic_ns(), swap, free]
        receipt(run / f"entry-sample-{i}.json", sample)
        samples.append(sample)
        if i < 2:
            time.sleep(1)
    if baseline is None:
        baseline = samples[0][1]
    entry = dict(
        driver_pid=os.getpid(), baseline=baseline, samples=samples, host_clear=True, desktop_empty=True
    )
    entry["reasons"] = explain(samples, baseline)
    receipt(run / "entry.json", entry)
    result = decision(entry, baseline, validate)
    receipt(run / "entry-decision.json", result)
    if not result["accepted"]:
        raise RuntimeError(result["error"] + " " + repr(result["reasons"]))
    return entry


def audit(run, baseline, validate):
    entry = json.loads((run / "entry.json").read_bytes())
    samples = [
        json.loads((run / f"entry-sample-{i}.json").read_bytes()) for i in range(3)
    ]
    if samples != entry["samples"]:
        raise RuntimeError("entry sample evidence changed")
    if entry.get("reasons") != explain(samples, baseline):
        raise RuntimeError("entry reasons changed")
    expected = decision(entry, baseline, validate)
    if json.loads((run / "entry-decision.json").read_bytes()) != expected:
        raise RuntimeError("entry decision changed")
    return expected


def replay(run, baseline, validate):
    if not audit(run, baseline, validate)["accepted"]:
        raise RuntimeError("rejected entry")
