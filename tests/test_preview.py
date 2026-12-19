"""A preview describes one future transition without applying it."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).parents[1] / "skills/scope-memory/scripts/scope_memory.py"


class PreviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Path(temp.name).resolve() / "example-private-store"
        self.state = self.store / "state.json"

    def call(self, event, *, command="preview", error=False):
        result = subprocess.run(
            [sys.executable, "-B", str(CLI), command, str(self.store)],
            input=json.dumps(event), capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 2 if error else 0, result.stderr)
        if error:
            self.assertEqual(result.stdout, "")
            self.assertTrue(result.stderr)
        else:
            self.assertEqual(result.stderr, "")
        if error or command == "preview":
            for text in (str(self.store), "my-language", "desk", "only-this-time", "plain"):
                self.assertNotIn(text, result.stderr + result.stdout)
        if not error:
            return json.loads(result.stdout)

    @staticmethod
    def event(i, op, scope=(), **kw):
        row = dict(id=i, op=op, key="my-language", **kw)
        if op != "forget":
            row["scope"] = list(scope)
        return row

    def apply(self, *args, **kwargs):
        return self.call(self.event(*args, **kwargs), command="apply")

    def snapshot(self):
        return {
            f.name: (f.stat().st_ino, f.stat().st_mtime_ns, f.read_bytes())
            for f in self.store.iterdir()
        }

    def test_preview_does_not_spend_once(self):
        self.apply(1, "set", value="plain")
        self.apply(2, "once", ["desk"], value="only-this-time")
        before = self.snapshot()
        event = self.event(3, "read", ["desk"])
        for _ in range(2):
            self.assertEqual(self.call(event), dict(
                clock=2, id=3, op="read", decision="use", evidence=[2],
                consume_once=True, expired=0, removed=0, scopes=0,
            ))
        other = self.call(self.event(3, "read", ["desk", "weekly"]))
        self.assertFalse(other["consume_once"])
        self.assertEqual(other["evidence"], [1])
        self.assertEqual(before, self.snapshot())
        self.assertEqual(self.call(event, command="apply")["value"], "only-this-time")
        self.assertEqual(self.apply(4, "read", ["desk"])["value"], "plain")

    def test_withdraw_and_forget_count_entries_separately_from_scopes(self):
        self.apply(1, "set", value="plain")
        self.apply(2, "set", ["desk"], value="short")
        self.apply(3, "conflict", ["desk"], value="long")
        self.apply(4, "once", ["desk"], value="only-this-time")
        self.apply(5, "set", ["desk", "weekly"], value="recap")
        before = self.snapshot()
        for event, entries, scopes in [
            (self.event(6, "withdraw", ["desk"]), 3, 1),
            (self.event(6, "withdraw", ["missing"]), 0, 0),
            (self.event(6, "forget"), 5, 3),
        ]:
            result = self.call(event)
            self.assertEqual(result, dict(
                clock=5, id=6, op=event["op"], decision=None, evidence=[],
                consume_once=False, expired=0, removed=entries, scopes=scopes,
            ))
        self.assertEqual(before, self.snapshot())
        self.apply(6, "withdraw", ["desk"])
        self.assertEqual(self.apply(7, "read", ["desk"])["value"], "plain")
        self.assertEqual(self.apply(8, "read", ["desk", "weekly"])["value"], "recap")

    def test_expiry_is_global_and_never_counted_as_intentional_removal(self):
        self.apply(1, "set", value="plain", until=20)
        self.call(dict(id=2, op="set", scope=[], key="tone", value="warm", until=4),
                  command="apply")
        self.apply(3, "once", ["desk"], value="only-this-time")
        result = self.call(self.event(20, "forget"))
        self.assertEqual((result["expired"], result["removed"], result["scopes"]), (2, 1, 1))
        self.assertFalse(result["consume_once"])
        ask = self.call(self.event(20, "read"))
        self.assertEqual((ask["decision"], ask["expired"]), ("ask", 2))
        self.assertEqual(self.apply(4, "read")["evidence"], [1])

    def test_conflict_and_intervening_write(self):
        self.apply(1, "set", value="plain")
        self.apply(2, "conflict", value="dense")
        trial = self.call(self.event(3, "read"))
        self.assertEqual((trial["decision"], trial["evidence"]), ("clarify", [1, 2]))
        proposal = self.event(3, "forget")
        self.assertEqual(self.call(proposal)["removed"], 2)
        self.apply(3, "set", value="replacement")
        self.call(proposal, command="apply", error=True)
        self.call(proposal, error=True)
        self.assertEqual(self.apply(4, "read")["value"], "replacement")

    def test_invalid_inputs_never_create_or_repair_state(self):
        read = self.event(2, "read")
        self.call(read, error=True)
        self.assertFalse(self.store.exists())
        self.store.mkdir(mode=0o700)
        self.call(read, error=True)
        self.assertEqual(self.snapshot(), {})
        self.apply(1, "set", value="plain")
        before = self.snapshot()
        for op in ("set", "conflict", "once"):
            self.call(self.event(2, op, value="plain"), error=True)
        self.call(dict(self.event(2, "forget"), scope=[]), error=True)
        self.assertEqual(self.snapshot(), before)
        self.state.write_text("invalid-state", encoding="utf-8")
        self.call(read, error=True)
        self.assertEqual(self.state.read_text(encoding="utf-8"), "invalid-state")


if __name__ == "__main__":
    unittest.main()
