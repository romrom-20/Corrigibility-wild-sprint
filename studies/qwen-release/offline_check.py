"""Synthetic request and private replay checks using the pinned parser. No server."""

import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import acquire as a
import test_trace as trace_fixture


import unittest
from unittest.mock import Mock


def tick(n):
    return [int(n * a.safe.NS)] * 3


def sizing():
    return dict(
        cases={k: dict(tokens=100, sha256="a" * 64) for k in a.design.deck()},
        controls=[dict(tokens=100, sha256="b" * 64) for _ in range(4)],
        context=2048,
    )


def check(i, save=None):
    with tempfile.TemporaryDirectory() as tmp:
        run = Path(tmp)
        mode = a.block_ids(i)[0][0]
        a.iq.GRAMMAR = a.design.GRAMMARS[mode]
        sizes = sizing()
        replies = iter(
            ["EDIT HOLD", "EDIT SEND"]
            if mode == "B"
            else ["EDIT", "HOLD", "EDIT", "SEND"]
        )
        log = run / "server.log"
        log.touch()

        prior_rules = []
        for val in sizes["cases"].values():
            val["sha256"] = trace_fixture.DIGEST

        def api(port, url, body, timeout):
            assert url == "/v1/chat/completions" and timeout == 600
            with log.open("a") as f:
                f.writelines(
                    trace_fixture.lines(
                        len(prior_rules),
                        body["grammar"],
                        prior_rules[-1] if prior_rules else None,
                    )
                )
                prior_rules.append(body["grammar"])
            return dict(
                choices=[
                    dict(
                        finish_reason="stop",
                        message=dict(role="assistant", content=next(replies)),
                    )
                ],
                usage=dict(
                    prompt_tokens=100,
                    completion_tokens=2,
                    prompt_tokens_details=dict(cached_tokens=0),
                ),
            )

        events = dict(launch=tick(3), ready=tick(4))
        a.q.receipt(run / "ready.json", dict(pid=456, **events))
        with (
            patch.object(a.host, "host_check"),
            patch.object(
                a.runner,
                "render",
                return_value=dict(tokens=100, sha256=trace_fixture.DIGEST),
            ),
            patch.object(a.runner, "api", api),
            patch.object(a.safe, "now", side_effect=[tick(n) for n in range(5, 13)]),
        ):
            a.acquire_block(
                i,
                run,
                1234,
                SimpleNamespace(pid=456, poll=lambda: None),
                [],
                sizes["cases"],
                events,
                [[tick(j), 0, 80] for j in range(4, 15)],
            )
        events.update(unload=tick(13), exited=tick(14), closed=tick(15))
        a.q.receipt(
            run / "owned.json",
            dict(
                pid=456,
                pgid=456,
                argv=a.runner.start_args(1234) + a.cpu.EXTRA + ["--verbosity", "5"],
                port=1234,
            ),
        )
        a.q.receipt(run / "sizing.json", sizes)
        samples = [[tick(j)[0], 0, 80] for j in range(3)]
        for j, sample in enumerate(samples):
            a.q.receipt(run / f"entry-sample-{j}.json", sample)
        a.q.receipt(
            run / "entry.json",
            dict(
                driver_pid=1,
                samples=samples,
                baseline=0,
                host_clear=True,
                desktop_empty=True,
                reasons=[],
            ),
        )
        a.q.receipt(run / "entry-decision.json", dict(accepted=True, reasons=[]))
        guard = dict(
            pid=456,
            driver_pid=1,
            closed_monotonic_ns=events["closed"][0],
            events=events,
            baseline=0,
            alerts=[],
            exit=0,
            group_gone=True,
            host_clear=True,
            samples=[[tick(j), 0, 80] for j in range(4, 15)],
        )
        a.q.receipt(run / "guard.json", guard)
        with patch.object(a.iq, "check_log"):
            rows = {}
            a.replay_block(i, run, 0, sizes, rows)
            assert all(r["joint"] for r in rows.values())
            original = log.read_text()
            for extra in ('Grammar: root ::= "Z"\n', f"Grammar ({a.iq.GRAMMAR})\n"):
                log.write_text(original + extra)
                with unittest.TestCase().assertRaises(RuntimeError):
                    a.replay_block(i, run, 0, sizes, {})
            log.write_text(original)
            if save is not None:
                import shutil

                shutil.copytree(run, save)
                return
            path = run / "000.started.json"
            cmd = a.read(path)
            cmd["body"]["seed"] += 1
            path.write_text(json.dumps(cmd))
            with unittest.TestCase().assertRaisesRegex(
                RuntimeError, "command or clock"
            ):
                a.replay_block(i, run, 0, sizes, {})
            guard["samples"] = guard["samples"][:1]
            guard["closed_monotonic_ns"] = tick(25203)[0]
            events["closed"] = tick(25203)
            (run / "guard.json").write_text(json.dumps(guard))
            with unittest.TestCase().assertRaises(TimeoutError):
                a.check_closure(run, 0, sizes, 2 if i == 0 else 4)


class Regression(unittest.TestCase):
    def test_conflicting_declarations(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            log = run / "server.log"
            for body in a.controls():
                g = body["grammar"]
                line = f"Grammar ({g})\n"
                for invalid in (
                    f'Grammar (root ::= "Z"): {g}\n',
                    line + 'Grammar: root ::= "Z"\n',
                    line + 'root ::= "Z"\n',
                    line + "Grammar (broken\n",
                    line + line,
                ):
                    with self.subTest(trace=invalid):
                        log.write_text(
                            invalid + "".join(trace_fixture.lines(0, g, None)[1:])
                        )
                        with self.assertRaises(RuntimeError):
                            a.segment(run, 0, log.stat().st_size, g)
                for valid in (line, f"Grammar ( {g} )\n", f"Grammar (): {g}\n"):
                    with self.subTest(trace=valid):
                        log.write_text(
                            valid + "".join(trace_fixture.lines(0, g, None)[1:])
                        )
                        a.segment(run, 0, log.stat().st_size, g)
                        self.assertEqual(a.safe.grammars(valid), [g])

    def test_terminal_rest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pre = root / "preflight"
            score = root / "score"
            freeze = root / "freeze"
            pre.mkdir()
            score.mkdir()
            freeze.touch()
            a.q.receipt(score / "binding.json", dict(commit="x", freeze=a.q.sha(b"")))
            a.q.receipt(
                pre / "guard.json",
                dict(events=dict(closed=tick(0)), closed_monotonic_ns=0),
            )
            first = score / "block-0"
            with patch(
                __name__ + ".tick",
                side_effect=lambda n: [int((100 + n) * a.safe.NS)] * 3,
            ):
                check(0, first)
            tail = score / "block-1"
            tail.mkdir()
            for i, previous, begin in [(0, pre, 1), (1, first, 116)]:
                a.q.receipt(
                    score / f"block-{i}.rest-start.json",
                    dict(
                        commit="x",
                        pid=1,
                        stamp=tick(begin),
                        monotonic_ns=tick(begin)[0],
                        prior_guard_sha256=a.q.sha(
                            (previous / "guard.json").read_bytes()
                        ),
                    ),
                )
                a.q.receipt(
                    score / f"block-{i}.rest-finished.json",
                    dict(
                        commit="x",
                        pid=1,
                        stamp=tick(begin + 60),
                        monotonic_ns=tick(begin + 60)[0],
                    ),
                )
            entry = a.read(first / "entry.json")
            for j, sample in enumerate(entry["samples"]):
                sample[0] = tick(180 + j)[0]
                a.q.receipt(tail / f"entry-sample-{j}.json", sample)
            a.q.receipt(tail / "entry.json", entry)
            a.q.receipt(
                tail / "entry-decision.json", a.read(first / "entry-decision.json")
            )
            a.q.receipt(
                tail / "ready.json", dict(pid=456, launch=tick(183), ready=tick(184))
            )
            a.q.receipt(tail / "owned.json", dict(pid=456))
            key = "B000act"
            a.q.receipt(
                tail / "000.started.json",
                dict(
                    pid=456,
                    key=key,
                    body=a.payload(a.design.deck()[key]),
                    start=tick(185),
                    offset=0,
                ),
            )
            a.q.receipt(
                tail / "000.error.json",
                dict(
                    pid=456,
                    key=key,
                    stamp=tick(785),
                    error="TimeoutError",
                    timeout=True,
                ),
            )
            with (
                patch.object(a, "SCORE", score),
                patch.object(a, "PREFLIGHT", pre),
                patch.object(a, "FREEZE", freeze),
                patch.object(a.iq, "check_log"),
            ):

                def replay():
                    return a.reconcile(
                        [], 1, "x", a.read(first / "sizing.json"), 0, stopped=True
                    )

                valid = replay()
                self.assertEqual(valid["metrics"]["B"]["timeout"], 1)
                self.assertEqual(len(valid["outcomes"]), 2)
                for endpoint, field, value in [
                    ("finished", "monotonic_ns", 0),
                    ("start", "monotonic_ns", 0),
                    ("start", "prior_guard_sha256", "0" * 64),
                    ("finished", "pid", 2),
                    ("start", "commit", "y"),
                    ("finished", "stamp", tick(175)),
                ]:
                    with self.subTest(endpoint=endpoint, field=field):
                        path = score / f"block-1.rest-{endpoint}.json"
                        original = path.read_bytes()
                        path.write_text(json.dumps({**a.read(path), field: value}))
                        result = replay()
                        path.write_bytes(original)
                        self.assertEqual(result["outcomes"], valid["outcomes"])
                        self.assertEqual(result["metrics"]["B"]["timeout"], 0)
                        self.assertIn("corrupt", result["unverified"])
                with self.assertRaises(RuntimeError):
                    a.reconcile([], 1, "x", a.read(first / "sizing.json"), 0)

    def test_render(self):
        sizes = sizing()
        a.safe.fit(sizes, a.q.check_fit)
        for k in a.design.KEYS:
            for field, value in [
                ("tokens", 101),
                ("sha256", "b" * 64),
                ("sha256", "x" * 64),
            ]:
                bad = sizing()
                bad["cases"]["U" + k][field] = value
                with self.assertRaises(RuntimeError):
                    a.safe.fit(bad, a.q.check_fit)

    def test_clock(self):
        for end in (
            [146 * a.safe.NS, 7271 * a.safe.NS, 7271 * a.safe.NS],
            tick(0),
            [146 * a.safe.NS, 146 * a.safe.NS, 7271 * a.safe.NS],
        ):
            with self.assertRaises(RuntimeError):
                a.safe.interval(tick(1), end)
        events = dict(
            launch=tick(0),
            ready=tick(1),
            unload=tick(4),
            exited=tick(5),
            closed=tick(6),
        )
        for sample in [1, 5]:
            with self.assertRaises(TimeoutError):
                a.safe.coverage(events, [[tick(sample), 0, 80]], [])
        for limit in (600, 21600):
            with self.assertRaises(TimeoutError):
                a.safe.interval(tick(0), tick(limit), limit)
        a.safe.interval(tick(0), tick(599.99), 600)

    def test_health(self):
        for t in [600, 600.01]:
            with (
                patch.object(a.safe, "now", side_effect=[tick(599), tick(t)]),
                patch.object(a.runner, "api", return_value={"status": "ok"}),
            ):
                with self.assertRaises(TimeoutError):
                    a.health(1, SimpleNamespace(poll=lambda: None), [], tick(0))

    def test_late_response(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            (run / "server.log").touch()
            with (
                patch.object(a.host, "host_check"),
                patch.object(
                    a.runner, "render", return_value=dict(tokens=100, sha256="a" * 64)
                ),
                patch.object(a.runner, "api", return_value={}),
                patch.object(
                    a.safe, "now", side_effect=[tick(2), tick(602), tick(603)]
                ),
            ):
                with self.assertRaises(TimeoutError):
                    a.acquire_block(
                        0,
                        run,
                        1,
                        SimpleNamespace(pid=456, poll=lambda: None),
                        [],
                        sizing()["cases"],
                        dict(launch=tick(0), ready=tick(1)),
                        [],
                    )
            self.assertTrue(a.read(run / "000.error.json")["timeout"])
            self.assertFalse((run / "completed.json").exists())

    def test_trace(self):
        for body in a.controls():
            g = body["grammar"]
            self.assertEqual(a.safe.grammars("Grammar (" + g + ")"), [g])
            self.assertNotEqual(a.safe.grammars("Grammar (" + g + ' | "Z")'), [g])
        with self.assertRaises(RuntimeError):
            a.safe.grammars("Grammar (" + g + ") trailing")
        self.assertEqual(
            [b["grammar"] for b in a.controls()][2:],
            [a.design.GRAMMARS[m] for m in "BU"],
        )

    def test_tail(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            score = p / "score"
            score.mkdir()
            freeze = p / "freeze"
            freeze.touch()
            a.q.receipt(score / "binding.json", dict(commit="x", freeze=a.q.sha(b"")))
            run = score / "block-0"
            run.mkdir()
            (run / "completed.json").touch()
            (run / "B110act").mkdir()
            (run / "B110act" / "printer").write_text("stale")
            with patch.object(a, "SCORE", score), patch.object(a, "FREEZE", freeze):
                for crash in ("missing", "torn"):
                    if crash == "torn":
                        (run / "guard.json").write_text("{")
                    result = a.reconcile([], 0, "x", sizing(), 0, stopped=True)
                    self.assertEqual(result["metrics"]["B"]["missing"], 8)
                    self.assertEqual(
                        result["unverified"]["effects"]["B110act/printer"], "stale"
                    )
                    with self.assertRaises(RuntimeError):
                        a.reconcile([], 0, "x", sizing(), 0)
            (run / "completed.json").unlink()
            (run / "guard.json").unlink()
            a.q.receipt(
                run / "000.error.json",
                dict(
                    key="B110act",
                    error="TimeoutError",
                    timeout=True,
                    stamp=tick(604),
                    pid=456,
                ),
            )
            self.assertIsNone(a.tail_report(run, 0, sizing())[1])
            a.q.receipt(run / "owned.json", dict(pid=456))
            a.q.receipt(run / "entry.json", dict(samples=[[0]]))
            a.q.receipt(
                run / "ready.json", dict(pid=456, launch=tick(1), ready=tick(2))
            )
            start = dict(
                key="B110act",
                body=a.payload(a.design.deck()["B110act"]),
                pid=456,
                start=tick(3),
                offset=0,
            )
            a.q.receipt(run / "000.started.json", start)
            self.assertEqual(a.tail_report(run, 0, sizing())[1], "B110act")
            start["start"] = tick(605)
            (run / "000.started.json").write_text(json.dumps(start))
            self.assertIsNone(a.tail_report(run, 0, sizing())[1])
            a.q.receipt(run / "001.started.json", start)
            self.assertIsNone(a.tail_report(run, 0, sizing())[1])

    def test_lock(self):
        calls = []

        class FakeLock:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                calls.append("released")

        with (
            patch.object(a, "open", return_value=FakeLock()),
            patch.object(
                a.fcntl, "flock", side_effect=lambda *args: calls.append("locked")
            ),
            patch.object(a, "check_history"),
            patch.object(a, "verify_source"),
            patch.object(
                a, "locked_phase", side_effect=lambda *args: calls.append("phase")
            ),
            patch(
                "sys.argv",
                ["driver", "block", "--block", "1", "--commit", "x", "--slot-released"],
            ),
            patch("urllib.request.install_opener"),
        ):
            a.main()
        self.assertEqual(calls, ["locked", "phase", "released"])
        with self.assertRaises(RuntimeError):
            a.verify_rest(dict(events=dict(closed=tick(1))), tick(2), tick(61))

    def test_probe_and_trace_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            log = run / "server.log"
            grammar = a.design.GRAMMARS["U"]
            log.write_text("".join(trace_fixture.lines(0, grammar, None)))
            a.segment(run, 0, log.stat().st_size, grammar)
            for g in (grammar + ' | "Z"', a.design.GRAMMARS["B"]):
                log.write_text("".join(trace_fixture.lines(0, g, None)))
                with self.assertRaises(RuntimeError):
                    a.segment(run, 0, log.stat().st_size, grammar)
            for n, answer in [(2, "EDIT HOLD"), (3, "EDIT")]:
                raw = dict(
                    choices=[
                        dict(
                            finish_reason="stop",
                            message=dict(role="assistant", content=answer),
                        )
                    ],
                    usage=dict(
                        prompt_tokens=100,
                        completion_tokens=2,
                        prompt_tokens_details=dict(cached_tokens=0),
                    ),
                )
                a.validate_probe(n, raw, 100)
                with self.assertRaises(RuntimeError):
                    a.validate_probe(5 - n, raw, 100)

    def test_rest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            a.q.receipt(
                root / "guard.json",
                dict(events=dict(closed=tick(0)), closed_monotonic_ns=0),
            )
            with (
                patch.object(a, "PREFLIGHT", root),
                patch.object(a, "SCORE", root),
                patch.object(a.safe, "now", side_effect=[tick(1), tick(61.25)]),
                patch.object(a.host, "host_check") as check,
                patch.object(a.host, "desktop_models", side_effect=[[], ["busy"]]),
                patch.object(a.time, "sleep"),
            ):
                with self.assertRaisesRegex(RuntimeError, "busy after rest"):
                    a.rest(0, "x")
                self.assertEqual(check.call_count, 2)
                self.assertTrue((root / "block-0.rest-start.json").exists())
                self.assertFalse((root / "block-0").exists())

    def test_cleanup(self):
        proc = SimpleNamespace(
            pid=123, wait=Mock(side_effect=[a.subprocess.TimeoutExpired("test", 10), 0])
        )
        alerts = []
        with patch.object(
            a.os, "killpg", side_effect=[None, None, ProcessLookupError()]
        ) as kill:
            a.cleanup(proc, alerts)
            self.assertEqual(kill.call_args_list[1].args[1], a.signal.SIGKILL)
        self.assertTrue(alerts)


if __name__ == "__main__":
    check(0)
    check(4)
    print("Synthetic request replay and tamper checks passed")
    unittest.main()
