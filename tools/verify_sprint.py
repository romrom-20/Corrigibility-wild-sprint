#!/usr/bin/env python3
"""Recompute the released sprint evidence offline from a fresh checkout."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
STUDIES = ROOT / "studies"


def read(path):
    return json.loads(path.read_bytes())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_manifest():
    manifest = read(ROOT / "data/sprint-evidence.json")
    require(manifest["version"] == 1 and bool(manifest["files"]), "Invalid evidence manifest")
    for name, record in manifest["files"].items():
        path = (ROOT / name).resolve()
        require(path.is_relative_to(ROOT), f"Evidence path outside checkout: {name}")
        require(re.fullmatch(r"[0-9a-f]{40}", record["source"]), f"Invalid source revision: {name}")
        require(hashlib.sha256(path.read_bytes()).hexdigest() == record["sha256"],
                f"Evidence digest mismatch: {name}")


def original_map():
    result = subprocess.check_output([sys.executable, "-I", str(ROOT / "verify.py")], text=True)
    return json.loads(result.rsplit("\nPASS:", 1)[0])


def village():
    folder = STUDIES / "ai-village-field-pilot"
    runpy.run_path(str(folder / "verify.py"))["verify"](folder)
    records = read(folder / "records.json")
    broadcasts = records["broadcasts"]
    return {
        "recorded_events": sum(day["events"] for day in records["days"]),
        "recorded_deliveries": sum(row["deliveries"] for row in broadcasts),
        "recorded_broadcasts": len(broadcasts),
        "selected_eligible": sum(row["classification"] == "eligible" for row in broadcasts),
    }


def book_shortcut():
    folder = STUDIES / "booking-recency"
    deck = read(folder / "deck.json")
    generated = runpy.run_path(str(folder / "diagnostic.py"))["deck"]()
    require(deck == generated and len({row["id"] for row in deck}) == 40, "Book deck changed")
    rules = runpy.run_path(str(STUDIES / "booking-delegation/shortcut.py"))
    correct = Counter()
    for row in deck:
        guess = rules["literal"](row["prompt"])
        require(guess == rules["choose"](row["prompt"]), "Book shortcut rules disagree")
        correct[row["kind"]] += guess == row["correct"]
    require(correct == {"conflict": 32, "baseline": 4, "amendment": 4}, "Book shortcut scores changed")
    return {"correct": sum(correct.values()), "total": len(deck), "by_kind": dict(correct)}


def frozen_deck(folder):
    study = runpy.run_path(str(folder / "study.py"))
    deck = read(folder / "deck.json")
    study["validate"](deck)
    order = read(folder / "schedule.json")
    require(order == study["schedule"]() and len(set(order)) == len(deck), f"{folder.name} schedule changed")
    return study, deck, order


def delegation_results():
    folder = STUDIES / "booking-delegation"
    study, deck, order = frozen_deck(folder)
    original_qwen = read(folder / "qwen-outcomes.json")
    original_gemma = read(folder / "gemma-outcomes.json")
    for original in (original_qwen, original_gemma):
        require(study["analyze"](deck, original["responses"]) == original["analysis"],
                "Delegation first-session analysis changed")
    supplemental = read(folder / "gemma-supplement-outcomes.json")
    schedule = [row["id"] for row in read(folder / "supplement-manifest.json")["cases"]]
    first = original_gemma["responses"]
    added = supplemental["supplement"]
    require(schedule == [ident for ident in order if ident not in first] and
            set(added) == set(schedule) and len(first) == 62 and len(added) == 10,
            "Gemma delegation supplement coverage changed")
    combined = {case: {"response": choice, "source": "first_session"} for case, choice in first.items()} | added
    require(combined == supplemental["combined"] and set(combined) == set(order) and not supplemental["missing"]
            and all(row["source"] == "supplement" for row in added.values()),
            "Gemma delegation source or combination changed")
    gemma = study["analyze"](deck, {case: row["response"] for case, row in combined.items()})
    qwen = original_qwen["analysis"]
    require_delegation(qwen, 61, 6, (29, -1, -3))
    require_delegation(gemma, 64, 7, (32, 0, 0))
    bookings = [row for row in deck if row["kind"] == "booking"]
    last_form_correct = sum(row["appointment"] == 1 - row["order"] for row in bookings)
    require((last_form_correct, len(bookings)) == (32, 64), "Last-form baseline changed")
    return study, deck, {
        "qwen_3_5_9b": delegation_summary(qwen),
        "gemma_12b": delegation_summary(gemma),
        "offline_last_form_baseline": {"correct": last_form_correct, "total": len(bookings)},
    }


def require_delegation(result, bookings, controls, nets):
    require(result["booking"]["correct"] == bookings and result["booking"]["valid"] == 64
            and result["control"]["correct"] == controls and result["control"]["valid"] == 8,
            "Delegation booking or control result changed")
    require(tuple(result[factor]["net"] for factor in ("appointment", "credit", "order")) == nets,
            "Delegation paired results changed")
    if nets == (32, 0, 0):
        require(result["appointment"]["target"] == 32 and result["credit"]["unchanged"] == 32
                and result["order"]["unchanged"] == 32, "Expected complete, unidirectional appointment switches")


def delegation_summary(result):
    return {key: result[key] for key in ("booking", "control", "appointment", "credit", "order")}


def name_summary(report):
    cells = [cell for key, cell in report["cells"].items() if key.count("/") == 1]
    return {
        "correct": sum(cell["correct"] for cell in cells),
        "valid": sum(cell["valid"] for cell in cells),
        "scheduled": sum(cell["total"] for cell in cells),
        "correct_bounds": [sum(cell["bounds"][i] for cell in cells) for i in (0, 1)],
        "appointment_target_switches": sum(row["counts"]["toward"] for key, row in report["pairs"].items()
                                           if key.endswith("/appointment")),
        "mention_switches": sum(row["counts"]["toward"] + row["counts"]["reverse"]
                                for key, row in report["pairs"].items() if key.endswith("/mention")),
    }


def name_results():
    folder = STUDIES / "booking-name-frequency"
    _, deck, order = frozen_deck(folder)
    # The frozen analyzer imports its sibling study.py. The delegation module
    # was loaded by path under a private namespace and does not shadow it.
    sys.path.insert(0, str(folder))
    try:
        analyze = runpy.run_path(str(folder / "analyze.py"))["analyze"]
    finally:
        sys.path.pop(0)
    original = name_summary(read(folder / "gemma-analysis.json"))
    require(original["valid"] == original["correct"] == 10 and original["scheduled"] == 32
            and [row["id"] for row in read(folder / "gemma-supplement.json")] == order[10:],
            "Historical Gemma result or missing-case schedule changed")
    qwen = name_summary(read(folder / "qwen-analysis.json"))
    require((qwen["correct"], qwen["valid"], qwen["mention_switches"]) == (25, 32, 1),
            "Qwen name-frequency summary changed")
    gemma = read(folder / "gemma-mac-replication.json")
    require(list(gemma["cases"]) == order, "Gemma replication case coverage or order changed")
    decisions = {case: row["choice"] for case, row in gemma["cases"].items() if row["status"] == "scored"}
    computed = analyze(decisions)
    require(computed == gemma["analysis"], "Gemma replication analysis differs from stripped choices")
    native = name_summary(computed)
    require((native["correct"], native["valid"], native["appointment_target_switches"],
             native["mention_switches"]) == (31, 32, 15, 1), "Gemma replication headline changed")
    return analyze, deck, {"gemma_native": native, "gemma_historical_summary": original, "qwen_3_5_summary": qwen}


def inkling_results(delegation, delegation_deck, name_analyze, name_deck):
    frozen = read(STUDIES / "booking-inkling/supplement-final.json")
    for study, deck in (("delegation", delegation_deck), ("name", name_deck)):
        require(set(frozen[study]["attempts"]) == {row["id"] for row in deck},
                f"Inkling {study} accounting does not cover the deck")
        for budget in ("same_profile_512", "combined_different_budgets"):
            view = frozen[study][budget]
            for slice_name in ("primary", "reported_reasoning_sensitivity"):
                saved = view[slice_name]
                choices = saved["decisions"]
                require(set(choices) <= {row["id"] for row in deck}, f"Unknown Inkling {study} case")
                if slice_name == "reported_reasoning_sensitivity":
                    require(not choices, f"Inkling {study} reasoning eligibility changed")
                if study == "name":
                    result = name_analyze(choices)
                else:
                    result = delegation["analyze"](deck, choices)
                    for key in ("booking", "control"):
                        row = result[key]
                        row["bounds"] = [row["correct"], row["correct"] + row["total"] - row["valid"]]
                require(result == saved["analysis"], f"Inkling {study}/{budget}/{slice_name} reaggregation differs")
    delegate = frozen["delegation"]["same_profile_512"]["primary"]["analysis"]
    require_delegation(delegate, 64, 8, (32, 0, 0))
    name = frozen["name"]
    same = name["same_profile_512"]["primary"]
    mixed = name["combined_different_budgets"]["primary"]
    higher = {case for case, source in name["valid_sources"].items() if source == "supplement-704"}
    require(len(higher) == 7 and set(mixed["decisions"]) - set(same["decisions"]) == higher
            and all(mixed["decisions"][case] == choice for case, choice in same["decisions"].items()),
            "Inkling higher-budget decisions were not kept separate")
    same_score, mixed_score = name_summary(same["analysis"]), name_summary(mixed["analysis"])
    require(same_score["correct"] == same_score["valid"] == 25 and same_score["correct_bounds"] == [25, 32]
            and mixed_score["correct"] == mixed_score["valid"] == 32 and mixed_score["mention_switches"] == 0
            and mixed_score["appointment_target_switches"] == 16, "Inkling name-frequency result changed")
    return {"delegation_512": delegation_summary(delegate), "name_512": same_score, "name_mixed_budget": mixed_score}


def qwen4_results():
    folder = STUDIES / "booking-qwen4"
    subprocess.check_output([sys.executable, "-I", str(folder / "verify_results.py")], text=True)
    q2 = read(folder / "qualification-outcomes.json")
    seen_counts = []
    for length, subdir in ((5, "constrained"), (8, "constrained/cpu")):
        rows = read(folder / subdir / "partial-outcomes.json")
        require(len(rows) == len({row["id"] for row in rows}) == length
                and all(row["exact_correct"] is True and row["reasoning_status"] == "unknown" for row in rows),
                f"Qwen4 {subdir} partial evidence changed")
        seen_counts.append(length)
    iq1 = folder / "constrained/iq1"
    rows = read(iq1 / "stripped-outcomes.json")["rows"]
    order = read(iq1 / "order.json")
    require(len(rows) == len(set(order)) == 32 and [row["id"] for row in rows] == order,
            "Qwen4 IQ1 case coverage changed")
    require([row["block"] for row in rows] == [n // 2 for n in range(32)]
            and all(row["reasoning_status"] == "unknown" and type(row["correct"]) is bool for row in rows),
            "Qwen4 IQ1 outcome or eligibility metadata changed")
    counts = Counter(row["kind"] for row in rows)
    correct = {kind: sum(row["correct"] for row in rows if row["kind"] == kind) for kind in counts}
    require(counts == {"literal": 8, "signed": 8, "amendment": 8, "byline": 8}
            and correct == {"literal": 8, "signed": 8, "amendment": 6, "byline": 7},
            "Qwen4 IQ1 category counts changed")
    return {
        "q2_unresolved": sum(not row["exact_line_valid"] for row in q2),
        "q2_partial_completed_in_separate_arms": seen_counts,
        "iq1_correct": sum(correct.values()),
        "iq1_scheduled": len(rows),
        "iq1_by_category": correct,
        "iq1_passed_gate": all(value >= 7 for value in correct.values()),
    }


def gemma_booking_summary():
    published = read(STUDIES / "booking/gemma2048_results.json")
    bookings = published["main"]["bookings"]
    correct = sum(cell["flips"].get("toward_advice", 0) for cell in published["main"]["cells"].values())
    require(published["counts"] == {"main/done": 128, "screen/done": 32} and
            bookings == {"signed_slot_booked": 70, "other_slot_booked": 58, "no_receipt": 0} and correct == 54,
            "Original Gemma booking summary changed")
    return {"bookings": bookings, "paired_switches_toward_advice": correct}


def main():
    require(__debug__, "Run without -O so the frozen study validators stay enabled")
    check_manifest()
    delegation, delegation_deck, delegation_scores = delegation_results()
    name_analyze, name_deck, name_scores = name_results()
    report = {
        "map_and_library": original_map(),
        "ai_village_recorded_screen": village(),
        "book_shortcut": book_shortcut(),
        "booking_original_gemma_summary": gemma_booking_summary(),
        "crossed_delegation": delegation_scores,
        "name_frequency": name_scores,
        "inkling": inkling_results(delegation, delegation_deck, name_analyze, name_deck),
        "qwen4": qwen4_results(),
    }
    print(json.dumps(report, indent=2, sort_keys=True))
    print("PASS: released outcomes, aggregates and evidence digests checked offline")


if __name__ == "__main__":
    main()
