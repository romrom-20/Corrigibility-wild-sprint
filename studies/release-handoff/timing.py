"""Read only the private timing fields needed for the I1 stop diagnosis."""
import json
from pathlib import Path
import re
import sys

from audit_local import check, digest, read
from inkling import SESSION, SMOKE


def private():
    old = SESSION.parent / "item57-cpu512-name-render-20261204"
    check(read(old / "verified-sizing.json")["smoke"] == SMOKE)
    previous = read(old / "smoke.json")
    check(previous["choices"][0]["finish_reason"] == "stop")
    check(previous["usage"]["prompt_tokens_details"]["cached_tokens"] == 0)
    metrics = previous["timings"]
    block = SESSION / "-2"
    log, = block.glob("*.log")
    text = log.read_text()
    events = {}
    for line in text.splitlines():
        match = re.match(r"^(\d+)\.(\d+)\.(\d+)\.(\d+) ",line)
        if not match:
            continue
        m,sec,ms,us = map(int, match.groups())
        timestamp = (60*m+sec)*1000000 + ms*1000 + us
        event = None
        if "model loaded" in line:
            event = "loaded"
        elif "processing task, is_child" in line:
            event = "task"
        elif "prompt processing, n_tokens" in line:
            event = "prompt_" + re.search(r"n_tokens =\s*(\d+)",line)[1]
        elif "cancel task" in line:
            event = "cancel"
        if event:
            check(event not in events)
            events[event] = timestamp
    check("n_gen =" not in text and "prompt eval time" not in text)
    check(text.index("Received second interrupt") < text.index("GGML_ASSERT"))
    end, = block.glob("*.chunk-end.json")
    samples = read(end)["samples"]
    return dict(previous={k:metrics[k] for k in ("prompt_n","prompt_ms","predicted_n","predicted_ms")},
                smoke_sha256=digest(old / "smoke.json"), log_sha256=digest(log),
                events_us=events, guard_samples=len(samples),
                max_sample_gap_s=round(max(b[0]-a[0] for a,b in zip(samples,samples[1:])),2))


if __name__ == "__main__":
    path = Path(__file__).with_name("timing.json")
    data = read(path)
    if "--private" in sys.argv:
        check(private() == data)
    check(data["log_sha256"] in read(path.with_name("I1.json"))["hashes"].values())
    events = data["events_us"]
    check(list(events) == ["loaded","task","prompt_10","prompt_29","cancel"])
    check(sorted(events.values()) == list(events.values()))
    old = data["previous"]
    check(old["prompt_n"] == 33 and old["predicted_n"] == 383)
    print("Prior control seconds", (old["prompt_ms"]+old["predicted_ms"])/1000,
          "I1 seconds from last reported prompt progress to cancellation",
          (events["cancel"]-events["prompt_29"])/1000000)
