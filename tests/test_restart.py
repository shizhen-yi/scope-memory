"""Run real subprocesses. Verify live bytes, restart and monotone write IDs."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "skills/scope-memory/scripts/scope_memory.py"


class Restart(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name).resolve() / "private"
        self.state = self.folder / "state.json"

    def submit(self, item, code=0):
        r = subprocess.run(
            [sys.executable, str(CLI), "apply", str(self.folder)],
            input=json.dumps(item),
            text=True,
            capture_output=True,
            timeout=10,
        )
        self.assertEqual(r.returncode, code, r.stderr)
        self.assertNotIn("discard_marker", r.stderr)
        if code:
            self.assertFalse(r.stdout)
        else:
            return json.loads(r.stdout)

    def test_forget_entire_key_no_leaked_copy(self):
        events = [
            dict(id=1, key="format", op="set", scope=[], value="keep"),
            dict(id=2, key="tone", op="set", scope=[], value="discard_marker_1"),
            dict(id=3, key="tone", op="set", scope=["A"], value="discard_marker_2"),
            dict(
                id=4, key="tone", op="conflict", scope=["A"], value="discard_marker_3"
            ),
            dict(
                id=5, key="tone", op="once", scope=["B", "x"], value="discard_marker_4"
            ),
        ]
        for item in events:
            self.submit(item)
        orphan = self.folder / (".scope-memory-" + "a" * 32 + ".tmp")
        orphan.write_text("discard_marker_5", encoding="utf-8")
        orphan.chmod(0o600)
        self.assertEqual(
            self.submit(dict(id=6, op="forget", key="tone")), {"ok": True, "clock": 6}
        )
        self.assertEqual(list(self.folder.iterdir()), [self.state])
        self.assertEqual(
            json.loads(self.state.read_bytes()), dict(clock=6, entries=[events[0]])
        )
        for old in events[1:]:
            self.submit(old, 2)
        for i, scope in enumerate([[], ["A"], ["B", "x"]], 7):
            self.assertEqual(
                self.submit(dict(id=i, op="read", scope=scope, key="tone")),
                dict(decision="ask", value=None, evidence=[]),
            )
        self.assertEqual(
            self.submit(dict(id=10, op="read", scope=[], key="format"))["value"], "keep"
        )
        self.assertEqual(self.state.stat().st_mode & 0o777, 0o600)
        self.assertNotIn(b"discard_marker", self.state.read_bytes())

    def test_unknown_files_untouched(self):
        event = dict(id=1, key="tone", op="read", scope=[])
        self.submit(event)
        before = self.state.read_bytes()
        for filename in [".state-user.tmp", "notes.txt"]:
            file = self.folder / filename
            file.write_text("preserved", encoding="utf-8")
            self.submit(dict(event, id=2), 2)
            self.assertEqual(file.read_bytes(), b"preserved")
            self.assertEqual(before, self.state.read_bytes())
            file.unlink()

    def test_hardlink_and_dangling_state(self):
        event = dict(id=1, key="tone", op="read", scope=[])
        self.submit(event)
        backup = self.folder.parent / "other"
        os.link(self.state, backup)
        self.submit(dict(event, id=2), 2)
        self.state.unlink()
        self.state.symlink_to(self.folder.parent / "missing")
        self.submit(dict(event, id=2), 2)
        self.assertTrue(self.state.is_symlink())
