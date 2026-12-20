"""Prospective gated I3. Import and tests never start a server."""
import fcntl
import json
import math
import os
import sys
import time
from urllib.request import Request, urlopen

import i2
from i2 import require

ROOT = i2.ROOT.with_name("release-887-i3")
FLAGS = [*i2.FLAGS, "--ctx-checkpoints", "0"]


def trace(log):
    i2.placement(log)
    require("context checkpoints disabled" in log and "created context checkpoint" not in log,
            "unexpected checkpoint configuration")


def collect(lines, timing, persist, *, diagnostic=False, tokens=33, pilot=False):
    """Store elapsed server times and monotonic arrival times separately."""
    start = timing.get("request_ns", time.monotonic_ns())
    content, reasoning = [], []
    finish = usage = last = None
    for raw in lines:
        received = time.monotonic_ns()-start
        if not raw.strip() or raw.startswith(b":"):
            continue
        require(raw.startswith(b"data:"), "unexpected SSE event")
        body = raw[5:].strip()
        if body == b"[DONE]":
            break
        event = json.loads(body)
        require("error" not in event, "server stream error")
        persist(event, received)
        progress = event.get("prompt_progress")
        if progress is not None:
            require(progress["total"] == tokens and progress["cache"] == 0, "wrong control")
            n = progress["processed"]
            require((0 <= n <= tokens if pilot else n in (0,tokens)) and "prompt_ms" not in timing, "split or duplicate prompt")
            if n == tokens:
                ms = progress["time_ms"]
                require(math.isfinite(ms) and ms >= 0, "bad progress clock")
                timing.update(prompt_ms=ms, prompt_arrival_ns=received)
        stats = event.get("timings")
        if stats and stats["predicted_n"] > 0:
            require("prompt_ms" in timing and stats["prompt_n"] == tokens and stats["cache_n"] == 0,
                    "missing prompt telemetry")
            # Server latches t_prompt_last at first sample, even if text is buffered.
            ms = stats["prompt_ms"]
            require(math.isfinite(ms) and ms >= timing["prompt_ms"], "bad first sample clock")
            if "sample_ms" not in timing:
                timing.update(sample_ms=ms, stats_arrival_ns=received, first_report_n=stats["predicted_n"])
            require(ms == timing["sample_ms"] and (last is None or stats["predicted_n"] >= last),
                    "nonmonotonic timing")
            last = stats["predicted_n"]
        if "usage" in event:
            require(usage is None, "duplicate usage")
            usage = event["usage"]
        for choice in event["choices"]:
            require(choice["index"] == 0 and finish is None, "unexpected choice")
            delta = choice["delta"]
            require(delta.get("role","assistant") == "assistant" and not delta.get("tool_calls"),
                    "unexpected response")
            content.append(delta.get("content") or "")
            reasoning.append(delta.get("reasoning_content") or "")
            finish = choice["finish_reason"]
    else:
        raise RuntimeError("incomplete stream")
    require((finish == "stop" or ((diagnostic or pilot) and finish == "length")) and usage and "sample_ms" in timing and
            usage["prompt_tokens"] == tokens and usage["prompt_tokens_details"]["cached_tokens"] == 0 and
            0 < last == usage["completion_tokens"] <= (8 if diagnostic else 512), "missing timing, stop or usage")
    return dict(usage=usage,choices=[dict(finish_reason=finish,message=dict(
        role="assistant",content="".join(content),reasoning_content="".join(reasoning)))])


def configure(a, *, root=ROOT, probe=None):
    expected = {
        "libllama-server-impl.dylib":"caa05a9e0ce787dd68df295d61f1506f04fd1c3f51d47ba250489fe5e959b2c3",
        "libggml-cpu.dylib":"2e9473ece8a8675fd88d091f8fef65429754602efacb8561e2a2aa96b8cd821b",
        "libllama.dylib":"a6fa4891a1ea8e95d4a7188c71116f2314a981f84589f953873ec72f81490200",
    }
    for name,digest in expected.items():
        require(a.sha((a.SERVER.parent/name).read_bytes()) == digest,"runtime drift")
    common = (a.SERVER.parent/"libllama-common.1.1.0.dylib").read_bytes()
    server = (a.SERVER.parent/"libllama-server-impl.dylib").read_bytes()
    require(b"--ctx-checkpoints" in common and all(key in server for key in
            (b"context checkpoints disabled",b"return_progress",b"prompt_progress",b"timings_per_token")),
            "unsupported runtime")
    pilot = hasattr(probe,"key")
    target = probe.prompt if pilot else a.SMOKE
    tokens = probe.tokens if pilot else 33
    invoked = False

    def chat(port,prompt):
        nonlocal invoked
        require(not invoked and prompt == target, "one frozen request only")
        invoked = True
        payload = dict(model="local",messages=[dict(role="user",content=prompt)],
                       temperature=0,seed=a.SEED,max_tokens=512 if probe is None else getattr(probe,"budget",8),cache_prompt=False,
                       stream=True,stream_options=dict(include_usage=True),
                       return_progress=True,timings_per_token=True)
        request = Request(f"http://127.0.0.1:{port}/v1/chat/completions",
                          json.dumps(payload).encode(),{"Content-Type":"application/json"})
        if probe is not None:
            probe.capture("request")
        timing = {"request_ns":time.monotonic_ns()}
        try:
            with (root/"events.jsonl").open("x") as out:
                def persist(event, ns):
                    if probe is not None:
                        probe.capture("event",ns)
                    out.write(json.dumps([ns,event])+"\n")
                    out.flush()
                with urlopen(request, timeout=a.PROFILE["request_timeout_s"]) as response:
                    if pilot:
                        with (root/"stream.sse").open("xb") as wire:
                            def lines():
                                for line in response:
                                    wire.write(line)
                                    yield line
                            return collect(lines(),timing,persist,tokens=tokens,pilot=True)
                    return collect(response,timing,persist,diagnostic=payload["max_tokens"] == 8,
                                   tokens=tokens,pilot=pilot)
        finally:
            timing["end_ns"] = time.monotonic_ns()
            a.write_new(root/"timing.json",timing)
    a.chat = chat


if __name__ == "__main__":
    if sys.argv[1:] != ["--authorized-control"]:
        raise SystemExit("Requires separate local slot assignment for I3")
    os.umask(0o077)
    with open("/tmp/booking-delegation-ollama.lock","a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        i2.run(root=ROOT, flags=FLAGS, trace=trace, configure=configure)
