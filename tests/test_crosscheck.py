"""Compare the storage engine to a read-time reconstruction on synthetic data."""

import json
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "skills/scope-memory/scripts"), str(ROOT / "eval")]
from memory_core import empty, step, validate_state
from reference import reference
from score import score


class CrossCheck(unittest.TestCase):
    def test_random_histories(self):
        rng = random.Random(29111)
        total = 0
        paths = [[], ["r"], ["r", "team"], ["r", "one"], ["s"], ["s", "team"]]
        for _ in range(100):
            events = []
            state = empty()
            for i in range(1, 81):
                op = rng.choice(
                    ["read"] * 4
                    + ["set"] * 3
                    + ["conflict"] * 3
                    + ["once", "once", "withdraw", "forget"]
                )
                event = dict(id=i, op=op, key=rng.choice(["tone", "tone", "style"]))
                if op != "forget":
                    event["scope"] = rng.choice(paths)
                if op in ["once", "set", "conflict"]:
                    event["value"] = rng.choice(["clear", "plain", "简明", "短句"])
                    if op != "once" and rng.random() < 0.4:
                        event["until"] = i + rng.randint(1, 8)
                events.append(event)
                state, result = step(state, event)
                if op == "read":
                    total += 1
                    self.assertEqual(result, reference(events))
        self.assertGreater(total, 2000)

    def test_invalid_state(self):
        entry = dict(id=1, op="once", scope=[], key="style", value="brief")
        for rows in [[dict(entry, op=[])], [entry, dict(entry, id=2, op="set")]]:
            with self.assertRaises(ValueError):
                validate_state({"clock": 2, "entries": rows})

    def test_grader_is_strict(self):
        good = dict(decision="use", value="English", evidence=[1])
        for bad in [
            dict(good, evidence=[True]),
            dict(good, evidence=[1.0]),
            dict(good, extra=0),
            dict(good, evidence=[1, 1]),
        ]:
            self.assertFalse(score(json.dumps(bad), dict(answer=good))["pass"])
        self.assertFalse(
            score(
                '{"decision":"use","decision":"use","value":"English","evidence":[1]}',
                dict(answer=good),
            )["pass"]
        )
