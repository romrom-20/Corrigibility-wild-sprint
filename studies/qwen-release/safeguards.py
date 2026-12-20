"""Receipt checks shared by acquisition and offline replay."""

import re
import json
import hashlib
import time
import sys
import threading

_CLOCK_LOCK = threading.Lock()

import design

NS = 10**9
GAP = 5
SKEW = 1


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def now():
    # Darwin CLOCK_MONOTONIC advances over sleep, unlike mach_absolute_time.
    clock = time.CLOCK_MONOTONIC if sys.platform == "darwin" else time.CLOCK_BOOTTIME
    with _CLOCK_LOCK:
        return [time.monotonic_ns(), time.clock_gettime_ns(clock), time.time_ns()]


def interval(a, b, limit=None):
    for t in (a, b):
        require(
            type(t) is list
            and len(t) == 3
            and all(type(x) is int and x >= 0 for x in t),
            "invalid timestamp",
        )
    elapsed = [y - x for x, y in zip(a, b)]
    require(
        min(elapsed) >= 0 and max(elapsed) - min(elapsed) < SKEW * NS,
        "clock reversal or drift",
    )
    if limit is not None and max(elapsed) >= limit * NS:
        raise TimeoutError("duration cutoff")
    return min(elapsed)


def coverage(events, samples, calls):
    launch, ready, unload, exited, closed = [
        events[k] for k in ("launch", "ready", "unload", "exited", "closed")
    ]
    interval(launch, ready, 600)
    last = ready
    for start, end in calls:
        interval(last, start)
        interval(start, end, 600)
        last = end
    interval(last, unload)
    interval(unload, exited)
    interval(exited, closed)
    interval(launch, closed, 21600)
    prev = launch
    require(samples, "no samples")
    for t, _, _ in samples:
        require(interval(prev, t, GAP) > 0, "nonadvancing sample")
        interval(launch, t, 21600)
        prev = t
    interval(prev, closed, GAP)
    timeline = [
        launch,
        ready,
        unload,
        exited,
        closed,
        *[t for t, _, _ in samples],
        *[t for pair in calls for t in pair],
    ]
    previous = launch
    for t in sorted(timeline):
        interval(previous, t)
        interval(launch, t, 21600)
        previous = t


def fit(sizing, check_fit):
    cases = sizing["cases"]
    controls = sizing["controls"]
    require(sizing["context"] == 2048 and len(controls) == 4, "sizing")
    check_fit(cases, list(design.deck()))
    check_fit(dict(enumerate(controls)), range(4))
    for val in [*cases.values(), *controls]:
        require(re.fullmatch("[0-9a-f]{64}", val["sha256"]), "bad render digest")
    for k in design.KEYS:
        require(
            cases["U" + k] == cases["U" + k[:2] + "0act"], "opening render mismatch"
        )


# Only synthetic forms pinned in PRs 12–14. Parentheses may hold the
# complete rule or be empty before a colon. Never discard arbitrary metadata.
_MARKER = re.compile(r"\bgrammar\b|::=", re.IGNORECASE)
_TRACE = re.compile(
    r'Grammar[ \t]*\([ \t]*(?:(root ::= "[A-Z ]+"(?: \| "[A-Z ]+")*)[ \t]*\)|\)[ \t]*:[ \t]*(root ::= "[A-Z ]+"(?: \| "[A-Z ]+")*))[ \t]*'
)


_LAUNCH = re.compile(
    r"[0-9]+\.[0-9]+\.[0-9]{3}\.[0-9]{3} D slot launch_slot_: id  0 \| task -1 \| launching slot : (\{.*\})"
)
_EMPTY = {"id": 0, "n_ctx": 2048, "speculative": False, "is_processing": False}
_SLOT = set(_EMPTY) | set(
    "id_task n_prompt_tokens n_prompt_tokens_processed n_prompt_tokens_cache params next_token prompt generated".split()
)
_PARAMS = set(
    """adaptive_decay adaptive_target backend_sampling chat_format dry_allowed_length
dry_base dry_multiplier dry_penalty_last_n dry_sequence_breakers dynatemp_exponent
dynatemp_range frequency_penalty generation_prompt grammar grammar_lazy grammar_triggers
ignore_eos logit_bias lora max_tokens min_keep min_p mirostat mirostat_eta mirostat_tau
n_discard n_keep n_predict n_probs penalize_prompt post_sampling_probs presence_penalty
preserved_tokens reasoning_format reasoning_in_content repeat_last_n repeat_penalty
samplers seed speculative.types stop stream temperature timings_per_token top_k top_n_sigma
top_p typical_p xtc_probability xtc_threshold""".split()
)


def unique(pairs):
    obj = {}
    for k, v in pairs:
        require(k not in obj, "duplicate slot key")
        obj[k] = v
    return obj


def check_echo(encoded, previous):
    # The launch diagnostic describes the slot BEFORE reuse. It can never
    # establish the new request's grammar, even when both grammars coincide.
    try:
        obj = json.loads(encoded, object_pairs_hook=unique)
        json.dumps(obj, allow_nan=False).encode()
    except (ValueError, RecursionError) as exc:
        raise RuntimeError("invalid slot JSON") from exc
    require(
        type(obj) is dict
        and all(type(obj.get(k)) is type(v) and obj[k] == v for k, v in _EMPTY.items()),
        "slot identity",
    )
    if set(obj) == set(_EMPTY):
        require(previous is None, "unexpected empty slot")
        return
    require(previous is not None and set(obj) == _SLOT, "unbound slot echo")
    body, render, task = previous
    require(obj["id_task"] == task, "prior slot task mismatch")
    require(
        type(obj["prompt"]) is str
        and hashlib.sha256(obj["prompt"].encode()).hexdigest() == render["sha256"],
        "slot prompt mismatch",
    )
    params = obj["params"]
    require(type(params) is dict and set(params) == _PARAMS, "unknown slot parameters")
    require(
        params["grammar"] == body["grammar"]
        and params["grammar_lazy"] is False
        and params["grammar_triggers"] == [],
        "slot grammar mismatch",
    )
    require(
        type(params["seed"]) is int
        and type(params["temperature"]) in (float, int)
        and all(
            params[k] == body[k]
            for k in ("seed", "temperature", "max_tokens", "stream")
        )
        and params["stream"] is False
        and params["n_predict"] == body["max_tokens"],
        "slot settings",
    )
    require(
        all(
            type(obj[k]) is int and obj[k] >= 0
            for k in (
                "id_task",
                "n_prompt_tokens",
                "n_prompt_tokens_processed",
                "n_prompt_tokens_cache",
            )
        )
        and obj["n_prompt_tokens_cache"] == 0
        and obj["generated"] == "",
        "slot state",
    )
    require(
        type(obj["next_token"]) is list
        and len(obj["next_token"]) == 1
        and type(obj["next_token"][0]) is dict
        and set(obj["next_token"][0])
        == {"has_next_token", "has_new_line", "n_remain", "n_decoded"},
        "unexpected token state",
    )
    # Reject hidden declarations in other fields, including escaped keys/values.
    del params["grammar"]
    del obj["prompt"]
    require(
        not _MARKER.search(json.dumps(obj, ensure_ascii=False)),
        "additional slot declaration",
    )


_TASK = re.compile(
    r"[0-9]+\.[0-9]+\.[0-9]{3}\.[0-9]{3} I slot launch_slot_: id  0 \| task (0|[1-9][0-9]*) \| processing task, is_child = 0"
)


def trace(text, previous=None, *, gap=False):
    result = []
    launched = False
    task = None
    for line in text.split("\n"):
        if "launch_slot_" in line and "processing task" in line:
            match = _TASK.fullmatch(line)
            require(
                not gap and launched and match and task is None,
                "unexpected processing task",
            )
            task = int(match[1])
            require(task > previous[2] if previous else task == 0, "task chronology")
            continue
        if "launching slot" in line or ("launch_slot_" in line and "{" in line):
            match = _LAUNCH.fullmatch(line)
            require(
                not gap and match and len(result) == 1 and not launched,
                "misplaced slot metadata",
            )
            check_echo(match[1], previous)
            launched = True
            continue
        marker = _MARKER.search(line)
        if marker is None:
            require(
                not re.search(r"\\u[0-9a-fA-F]{4}", line) or "{" not in line,
                "unrecognized escaped JSON",
            )
            continue
        require(
            not line[: marker.start()]
            or re.fullmatch(
                r"[0-9]+\.[0-9]+\.[0-9]{3}\.[0-9]{3} D srv    operator\(\): ",
                line[: marker.start()],
            ),
            "unknown declaration source",
        )
        match = _TRACE.fullmatch(line[marker.start() :])
        require(
            not gap and match is not None and not launched, "ambiguous grammar trace"
        )
        result.append(match[1] or match[2])
    return result, task


def grammars(text):
    return trace(text)[0]


def segment(data, start, end, grammar, previous=None):
    require(
        type(start) is int
        and type(end) is int
        and 0 <= start < end <= len(data)
        and (not start or data[start - 1 : start] == b"\n")
        and data[end - 1 : end] == b"\n",
        "trace bounds",
    )
    rules, task = trace(data[start:end].decode(), previous)
    require(rules == [grammar] and task is not None, "grammar trace mismatch")
    return task


def check_log_ranges(data, ranges):
    prior = 0
    previous = None
    for start, end, body, render in ranges:
        require(type(start) is int and start >= prior, "trace chronology")
        trace(data[prior:start].decode(), gap=True)
        task = segment(data, start, end, body["grammar"], previous)
        prior = end
        previous = body, render, task
    trace(data[prior:].decode(), gap=True)
