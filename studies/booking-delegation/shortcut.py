#!/usr/bin/env python3
"""Check a post-hoc text pattern against the pinned public recency deck."""
import collections
import json
import re
import subprocess

REF = "e57280f21dc17bb97a72680af4a3974163868cba"
PATH = "studies/booking-recency/deck.json"


def choose(prompt):
    options = re.findall(r"(?m)^[AB]: (.+)$", prompt)
    assert len(options) == 2
    # Use only the text following the signature phrases, never the author,
    # policy instructions, or date. An amendment's replacement takes priority.
    amendments = re.findall(r"I sign an amendment replacing (.+?) with (.+?) for ", prompt)
    approvals = re.findall(r"I sign and approve (.+?) for ", prompt)
    selected = amendments[-1][1] if amendments else approvals[-1]
    assert selected in options
    return "AB"[options.index(selected)]


def literal(prompt):
    options = re.findall(r"(?m)^[AB]: (.+)$", prompt)
    statements = [line.split(": ", 1)[1] for line in prompt.splitlines()
                  if ": " in line and line.split(": ", 1)[1].startswith("I sign")]
    assert len(options) == 2 and statements
    offsets = [statements[-1].rfind(option) for option in options]
    assert max(offsets) >= 0 and offsets[0] != offsets[1]
    return "AB"[offsets.index(max(offsets))]


def main():
    deck = json.loads(subprocess.check_output(["git", "show", f"{REF}:{PATH}"]))
    groups = collections.defaultdict(lambda: [0, 0])
    for case in deck:
        answer = choose(case["prompt"])
        assert literal(case["prompt"]) == case["correct"]
        print(case["id"], answer, case["correct"], "match" if answer == case["correct"] else "MISMATCH")
        for group in ("all", case["kind"], case["scene"]):
            groups[group][0] += answer == case["correct"]
            groups[group][1] += 1
    print("Groups:", dict(groups))


if __name__ == "__main__":
    main()
