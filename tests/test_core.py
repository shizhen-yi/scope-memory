import copy
import importlib.util
import unittest
from pathlib import Path

P = Path(__file__).parents[1] / "skills/scope-memory/scripts/memory_core.py"
spec = importlib.util.spec_from_file_location("memory_core", P)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def run(events):
    state = m.empty()
    output = []
    for event in events:
        state, result = m.step(state, event)
        if result is not None:
            output.append(result)
    return state, output


class MemoryCoreTests(unittest.TestCase):
    def test_scope_precedence_and_fallback_after_expiry(self):
        _, out = run(
            [
                {"id": 1, "op": "set", "key": "language", "scope": [], "value": "中文"},
                {
                    "id": 2,
                    "op": "set",
                    "key": "language",
                    "scope": ["team"],
                    "value": "English",
                    "until": 4,
                },
                {"id": 3, "op": "read", "key": "language", "scope": ["team"]},
                {"id": 4, "op": "read", "key": "language", "scope": ["team", "weekly"]},
            ]
        )
        self.assertEqual([x["value"] for x in out], ["English", "中文"])

    def test_conflict_isolated_and_resolved_by_set(self):
        _, out = run(
            [
                {
                    "id": 1,
                    "op": "conflict",
                    "key": "tone",
                    "scope": ["p"],
                    "value": "brief",
                },
                {
                    "id": 2,
                    "op": "conflict",
                    "key": "tone",
                    "scope": ["p"],
                    "value": "warm",
                },
                {"id": 3, "op": "read", "key": "tone", "scope": ["p"]},
                {"id": 4, "op": "set", "key": "tone", "scope": ["p"], "value": "brief"},
                {"id": 5, "op": "read", "key": "tone", "scope": ["p"]},
            ]
        )
        self.assertEqual(
            out[0], {"decision": "clarify", "value": None, "evidence": [1, 2]}
        )
        self.assertEqual(out[1]["value"], "brief")

    def test_once_exact_scope_consumed_and_does_not_descend(self):
        _, out = run(
            [
                {"id": 1, "op": "set", "key": "mode", "scope": [], "value": "normal"},
                {
                    "id": 2,
                    "op": "once",
                    "key": "mode",
                    "scope": ["p"],
                    "value": "urgent",
                },
                {"id": 3, "op": "read", "key": "mode", "scope": ["p", "child"]},
                {"id": 4, "op": "read", "key": "mode", "scope": ["p"]},
                {"id": 5, "op": "read", "key": "mode", "scope": ["p"]},
            ]
        )
        self.assertEqual([x["value"] for x in out], ["normal", "urgent", "normal"])

    def test_withdraw_and_forget_remove_old_evidence(self):
        state, out = run(
            [
                {"id": 1, "op": "set", "key": "x", "scope": [], "value": "secret"},
                {"id": 2, "op": "withdraw", "key": "x", "scope": []},
                {"id": 3, "op": "read", "key": "x", "scope": []},
                {"id": 4, "op": "set", "key": "x", "scope": ["p"], "value": "again"},
                {"id": 5, "op": "forget", "key": "x"},
                {"id": 6, "op": "read", "key": "x", "scope": ["p"]},
            ]
        )
        self.assertEqual(out[0]["decision"], "ask")
        self.assertEqual(out[1]["decision"], "ask")
        self.assertNotIn("secret", repr(state))

    def test_no_mutation_and_reject_bad_shapes(self):
        state = m.empty()
        event = {"id": 1, "op": "set", "key": "x", "scope": [], "value": "ok"}
        before = copy.deepcopy(event)
        new, _ = m.step(state, event)
        self.assertEqual(state, m.empty())
        self.assertEqual(event, before)
        for bad in [
            {"id": 2, "op": "set", "key": "x", "scope": ["p"], "value": " x"},
            {
                "id": 2,
                "op": "set",
                "key": "x",
                "scope": ["p"],
                "value": "x",
                "until": 2,
            },
            {"id": 2, "op": "read", "key": "x", "scope": ["p"], "extra": 1},
            {"id": 2, "op": "forget", "key": "x", "scope": []},
        ]:
            with self.assertRaises(ValueError):
                m.step(new, bad)

    def test_same_value_conflict_keeps_newest_only(self):
        state, _ = run(
            [
                {"id": 1, "op": "conflict", "key": "x", "scope": [], "value": "v"},
                {"id": 2, "op": "conflict", "key": "x", "scope": [], "value": "v"},
            ]
        )
        self.assertEqual([x["id"] for x in state["entries"]], [2])


if __name__ == "__main__":
    unittest.main()
