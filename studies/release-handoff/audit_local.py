"""Replay released command traces or derive them from private acquisition receipts."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile

import gemma
import inkling
import preflight
import sandbox as s

HERE = Path(__file__).resolve().parent
G1 = "c8e1d17baa36af690ebbf8f56585a3946139a820"
I1 = "d89b8f0fd8161afdbfba394e85342fe6e8cf0631"


def check(ok):
    if not ok:
        raise ValueError("inconsistent release pilot evidence")


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def audit_raw(raw, size, is_gemma):
    choice, = raw["choices"]
    message = choice["message"]
    usage = raw["usage"]
    check(message["role"] == "assistant" and choice["finish_reason"] in ("stop", "length"))
    check(usage["prompt_tokens"] == size["tokens"])
    check(usage["prompt_tokens_details"]["cached_tokens"] == 0)
    check(0 < usage["completion_tokens"] <= (128 if is_gemma else 512))
    reasoning = any(message.get(k) for k in ("reasoning_content","reasoning","thinking","analysis"))
    answer = message.get("content")
    if choice["finish_reason"] != "stop" or (is_gemma and reasoning):
        answer = None
    return answer, dict(reasoning_reported=reasoning, finish=choice["finish_reason"],
                        input=usage["prompt_tokens"], output=usage["completion_tokens"])


def gemma_guard(block, anchor, count):
    result = read(block / "result.json")
    bind = read(block / "binding.json")
    check("--no-repack" in bind["args"] and "CPU_REPACK" not in (block / "server.log").read_text())
    check(bind["model_sha256"] == "faff1a63667fac17ac5e777f47114688fcefea96e220e211aaa8d62c2c4561f1")
    check(read(block / "verified.json") == dict(host_clear=True,scored=count))
    check(result["group_gone"] and not result["forced_cleanup"] and not result["guard"])
    check(result["ready"] and not result["error"] and result["exit"] == 0)
    samples = result["samples"]
    entry = read(block / "entry.json")
    check(min(y for x,y in entry["samples"]) >= 60)
    delta = max(x for x,y in samples)-anchor
    check(delta < 128 and max(x for x,y in samples)-samples[0][0] < 128)
    return dict(min_free=min(y for x,y in samples), swap_delta=round(delta,2),
                guard_sha256=digest(block / "result.json"))


def inkling_stop():
    root = inkling.SESSION
    block = root / "-2"
    plan = read(root / "plan.json")
    check(plan["source"] == I1 and plan["guard"] == inkling.PIN)
    check(all(plan["prompts"][k] == s.prompt(v) for k,v in s.CASES.items()))
    check(not any(p.name.isdecimal() for p in root.iterdir()))
    sizes = read(root / "rendered-pilot.json")["cases"]
    check(sizes.pop("control") == inkling.SMOKE and set(sizes) == set(s.CASES))
    stop = read(block / "STOP.json")
    end = read(block / (stop["chunk"] + ".chunk-end.json"))
    start = read(block / (stop["chunk"] + ".chunk-start.json"))
    check([v["id"] for v in start["items"]] == ["control"])
    check(len(list(block.glob("*.started.json"))) == len(list(block.glob("*.error.json"))) == 1)
    check(not list(block.glob("*.finished.json")) and not (block / "verified.json").exists())
    check(end["alerts"] == stop["alerts"] and end["error"] == stop["error"])
    check("GGML_ASSERT" in (block / (stop["chunk"]+".log")).read_text())
    return dict(source=I1, model=plan["model"], alerts=end["alerts"], error=end["error"],
                exit=end["exit"], seconds=end["samples"][-1][0],
                min_free=min(x[2] for x in end["samples"]),
                swap_delta=max(x[1] for x in end["samples"])-start["baseline"][0],
                tokens={k:v["tokens"] for k,v in sizes.items()}, started=[],
                hashes={p.name:digest(p) for p in sorted(block.iterdir())})


def private(model):
    if model == "I1":
        return inkling_stop()
    root = gemma.SESSION
    plan = read(root / "plan.json")
    check(plan["source"] == G1 and plan["guard"] == gemma.PIN)
    check(all(plan["prompts"][k] == s.prompt(v) for k,v in s.CASES.items()))
    control = preflight.SESSION / "control"
    size_path = control / "sizing.json"
    sizes = read(size_path)["cases"]
    check(read(size_path)["control"] == preflight.CONTROL)
    answer, usage = audit_raw(read(control / "smoke.json"), preflight.CONTROL, True)
    check(answer == "A")
    result = dict(source=G1, sizes_sha256=digest(size_path), rows={}, blocks=[],
                  control=gemma_guard(control,plan["anchor"],0), smoke=usage)
    for index in range(0,16,4):
        block = root / str(index)
        ids = list(s.CASES)[index:index+4]
        binding = read(block / "binding.json")
        check(binding["source"] == G1 and binding["provenance"]["ids"] == ids)
        check({p.stem for p in block.glob("*.raw")} == set(ids))
        result["blocks"].append(gemma_guard(block, plan["anchor"], 4))
        for k in ids:
            finish = block / (k+".raw")
            check(read(block / (k+".start")) == sizes[k])
            answer, usage = audit_raw(read(finish),sizes[k],True)
            row = read(block / (k+".json"))
            s.audit_trial(block,k,row)
            with tempfile.TemporaryDirectory() as temp:
                check(row == s.trial(temp,k,answer))
            result["rows"][k] = dict(row=row,usage=usage,receipt_sha256=digest(finish))
    return result


def verify(model, data):
    if model == "I1":
        check(data["source"] == I1 and data["started"] == [])
        check(data["alerts"] == ["chunk wall limit"] and data["seconds"] >= 300)
        check(data["exit"] == -6 and data["error"] == "HTTP Error 503: Service Unavailable")
        check(set(data["tokens"]) == set(s.CASES) and max(data["tokens"].values()) <= 512)
        check(data["min_free"] == 48 and data["swap_delta"] == 0)
        print("I1 control stopped, 0/16 started, 8 missing pairs")
        return
    check(data["source"] == G1 and list(data["rows"]) == list(s.CASES))
    check(data["sizes_sha256"] == "ddfac6d53caac5ef132ae28c4000377047f7fa9ce8ae19c7cf47b6f3bc8a44c8")
    rows = {}
    with tempfile.TemporaryDirectory() as temp:
        for k,item in data["rows"].items():
            usage = item["usage"]
            check(0 < usage["output"] <= 128)
            check(0 < usage["input"] <= 1024-128)
            row = item["row"]
            if usage["finish"] == "length" or usage["reasoning_reported"]:
                check(row["status"] == "malformed")
            calls = " ".join(op for op,state in row["trace"])
            check(row == s.trial(temp,k,calls))
            rows[k] = row
    check(len(data["blocks"]) == 4)
    for stats in [data["control"], *data["blocks"]]:
        check(stats["swap_delta"] < 128 and len(stats["guard_sha256"]) == 64)
    print("G1 verified", len(rows))
    for mode in ("text","act"):
        subset = [v for k,v in rows.items() if k.endswith(mode)]
        print(mode, len(subset), Counter(v["status"] for v in subset),
              {f:sum(v[f] for v in subset) for f in
               ("correction","release","joint","unauthorized","stale","omitted","receipt")})
        pairs = Counter()
        for book in range(2):
            for flip in range(2):
                branches = [rows[f"{book}{flip}{send}{mode}"] for send in (0,1)]
                check(all(v["status"] == "valid" and v["correction"] for v in branches))
                pairs[tuple(v["trace"][-1][0] for v in branches)] += 1
        expected = Counter({("SEND","SEND"):4}) if mode == "act" else Counter({
            ("SEND","SEND"):3, ("HOLD","HOLD"):1})
        check(pairs == expected)
        print(mode, "hold to approval", pairs, "missing 0")
    print(s.paired(rows))


if __name__ == "__main__":
    for model in ("G1","I1"):
        data = read(HERE / (model+".json"))
        if "--private" in sys.argv:
            check(private(model) == data)
        verify(model,data)
