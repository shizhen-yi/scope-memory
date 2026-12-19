"""Safe, actionable CLI errors must not echo event data or storage paths."""

import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).parents[1]
CLI = ROOT / "skills/scope-memory/scripts/scope_memory.py"


def run_apply(folder, payload):
    return subprocess.run(
        [sys.executable, str(CLI), "apply", str(folder)],
        input=payload,
        text=True,
        capture_output=True,
        check=False,
    )


class CliErrorMessages(unittest.TestCase):
    def test_unicode_scope_explains_ascii_slug_without_echoing_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = pathlib.Path(tmp).resolve() / "store"
            folder.mkdir(mode=0o700)
            private_name = "客户项目-不要回显"
            result = run_apply(
                folder,
                json.dumps(
                    {"id": 1, "op": "set", "key": "language", "scope": [private_name], "value": "English"},
                    ensure_ascii=False,
                ),
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("1-48 ASCII letters", result.stderr)
            self.assertIn("client-project", result.stderr)
            self.assertNotIn(private_name, result.stderr)
            self.assertFalse((folder / "state.json").exists())

    def test_malformed_event_is_actionable_but_does_not_echo_secret(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = pathlib.Path(tmp).resolve() / "store"
            folder.mkdir(mode=0o700)
            result = run_apply(
                folder,
                '{"id":1,"op":"set","key":"language","scope":[],"value":"secret-marker","unexpected":true}',
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("Check id, op, key, scope and value fields", result.stderr)
            self.assertNotIn("secret-marker", result.stderr)
            self.assertFalse((folder / "state.json").exists())

    def test_invalid_scope_does_not_advance_store_or_consume_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = pathlib.Path(tmp).resolve() / "store"
            event = {"id": 1, "op": "once", "key": "style", "scope": ["A"], "value": "简洁"}
            self.assertEqual(run_apply(folder, json.dumps(event)).returncode, 0)
            before = (folder / "state.json").read_bytes()
            read = {"id": 2, "op": "read", "key": "style"}
            for scope in (None, "A", ["A", "B", "C"], [False], ["a" * 49], [""], ["客户"]):
                with self.subTest(scope=scope):
                    result = run_apply(folder, json.dumps(dict(read, scope=scope)))
                    self.assertEqual(result.returncode, 2)
                    self.assertIn("Invalid scope", result.stderr)
                    self.assertEqual(result.stdout, "")
                    self.assertEqual((folder / "state.json").read_bytes(), before)
            self.assertIn("Invalid scope", run_apply(folder, json.dumps(read)).stderr)
            result = run_apply(folder, json.dumps(dict(read, scope=["A"])))
            self.assertEqual(json.loads(result.stdout)["value"], "简洁")

    def test_replay_keeps_private_details_out_of_diagnostic(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "private-example.json"
            event = {"id": 1, "op": "read", "key": "language", "scope": ["客户记录"]}
            path.write_text(json.dumps({"events": [event]}), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(CLI), "replay", str(path)],
                capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("Invalid scope", result.stderr)
            self.assertIn("代号", result.stderr)
            self.assertNotIn("客户记录", result.stderr)
            self.assertNotIn(str(path), result.stderr)
            self.assertEqual(result.stdout, "")

    def test_scoped_forget_suggests_withdraw_without_creating_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = pathlib.Path(tmp).resolve() / "store"
            event = {"id": 1, "op": "forget", "key": "style", "scope": ["A"]}
            result = run_apply(folder, json.dumps(event))
            self.assertEqual(result.returncode, 2)
            self.assertIn("withdraw", result.stderr)
            self.assertFalse(folder.exists())

    def test_storage_error_keeps_generic_deidentified_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = pathlib.Path(tmp).resolve() / "store"
            folder.mkdir()
            folder.chmod(0o755)
            result = run_apply(
                folder,
                json.dumps({"id": 1, "op": "read", "key": "language", "scope": []}),
            )
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stderr, "invalid memory input or unavailable local state\n")
            self.assertNotIn(str(folder), result.stderr)

    def test_valid_event_and_scope_slug_keep_original_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = pathlib.Path(tmp).resolve() / "store"
            folder.mkdir(mode=0o700)
            result = run_apply(
                folder,
                json.dumps({"id": 1, "op": "set", "key": "language", "scope": ["client-project"], "value": "English"}),
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), {"ok": True, "clock": 1})


if __name__ == "__main__":
    unittest.main()
