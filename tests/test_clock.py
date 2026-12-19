"""Read-only clock checks against disposable stores and independent CLI processes."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "skills/scope-memory/scripts/scope_memory.py"


class Clock(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.store = self.base / "fictional-private-project"
        self.key = "fictional-key"
        self.value = "fictional-value"
        self.state = self.store / "state.json"

    def cli(self, *args, stdin=""):
        return subprocess.run([sys.executable, "-B", str(CLI), *args], input=stdin,
                              text=True, capture_output=True, timeout=10)

    def event(self, number, op, value=None, extra=None):
        row = {"id": number, "key": self.key, "op": op}
        if op != "forget":
            row["scope"] = []
        if value is not None:
            row["value"] = value
        if extra:
            row.update(extra)
        return self.cli("apply", self.store, stdin=json.dumps(row))

    def apply(self, *args):
        result = self.event(*args)
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        return json.loads(result.stdout)

    def inspect(self, expected):
        result = self.cli("clock", self.store)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, "")
        self.assertEqual(result.stdout, '{"clock":%d}\n' % expected)

    def rejected(self, path=None):
        result = self.cli("clock", self.store if path is None else path)
        self.assertEqual((result.returncode, result.stdout), (2, ""))
        self.assertEqual(result.stderr, "invalid memory input or unavailable local state\n")

    def snapshot(self):
        stat = self.store.stat()
        files = {p.name: (p.stat().st_ino, p.stat().st_mtime_ns, p.read_bytes())
                 for p in self.store.iterdir()}
        return stat.st_mtime_ns, files

    def test_repeated_inspections_preserve_once_and_expiry(self):
        self.apply(1, "set", "brief", {"until": 5})
        self.apply(2, "once", self.value)
        before = self.snapshot()
        self.inspect(2)
        self.inspect(2)
        self.assertEqual(before, self.snapshot())
        self.assertEqual(self.apply(3, "read"), {"decision": "use", "value": self.value, "evidence": [2]})
        self.inspect(3)
        self.assertEqual(self.apply(4, "read")["value"], "brief")
        self.inspect(4)
        self.assertEqual(self.apply(5, "read")["decision"], "ask")
        self.inspect(5)

    def test_no_invented_clock_for_fresh_or_missing_directory(self):
        self.rejected()
        self.assertFalse(self.store.exists())
        self.store.mkdir(mode=0o700)
        self.rejected()
        self.assertEqual(list(self.store.iterdir()), [])

    def test_lost_read_never_reappears_in_a_clock_response(self):
        self.apply(11, "once", self.value)
        self.assertEqual(self.event(18, "read").returncode, 0)
        self.inspect(18)
        self.assertEqual(self.event(18, "read").returncode, 2)
        self.inspect(18)
        self.assertEqual(self.apply(19, "read")["decision"], "ask")
        self.apply(21, "forget")
        self.inspect(21)

    def test_matching_writer_leftover_is_not_removed_or_promoted(self):
        self.apply(2, "set", self.value)
        temp = self.store / (".scope-memory-" + "0" * 32 + ".tmp")
        temp.write_text('{"clock":3,"entries":[]}', encoding="utf-8")
        temp.chmod(0o600)
        before = self.snapshot()
        self.inspect(2)
        self.assertEqual(before, self.snapshot())
        self.apply(3, "forget")
        self.assertFalse(temp.exists())

    def test_reject_unfinished_first_write_and_unrelated_files(self):
        self.store.mkdir(mode=0o700)
        temp = self.store / (".scope-memory-" + "1" * 32 + ".tmp")
        temp.write_text(self.value, encoding="utf-8")
        temp.chmod(0o600)
        self.rejected()
        temp.unlink()
        self.apply(1, "set", self.value)
        unexpected = self.store / "extra"
        unexpected.touch(mode=0o600)
        self.rejected()
        self.assertTrue(unexpected.exists())

    def test_invalid_json_and_invalid_stored_state_are_not_disclosed(self):
        self.apply(2, "set", self.value)
        for raw in (self.value, '{"clock":false,"entries":[]}',
                    '{"clock":1,"clock":2,"entries":[]}', '{"clock":3,"entries":[false]}'):
            with self.subTest(raw=raw):
                self.state.write_text(raw, encoding="utf-8")
                before = self.snapshot()
                self.rejected()
                self.assertEqual(before, self.snapshot())

    def test_store_policy_matches_writer(self):
        self.apply(1, "set", self.value)
        alias = self.base / "alias"
        alias.symlink_to(self.store, target_is_directory=True)
        self.rejected(alias)
        self.state.chmod(0o644)
        self.rejected()
        self.state.chmod(0o600)
        self.store.chmod(0o755)
        self.rejected()
        self.store.chmod(0o700)
        os.link(self.state, self.base / "second-name")
        self.rejected()
        self.state.unlink()
        self.state.symlink_to(self.base / "second-name")
        self.rejected()


if __name__ == "__main__":
    unittest.main()
