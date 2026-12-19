"""Black-box subprocess tests for scope-memory's local CLI."""

import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).parents[1]
CLI = ROOT / "skills/scope-memory/scripts/scope_memory.py"


def event(eid, op, key="language", scope=None, value=None):
    out = {"id": eid, "op": op, "key": key}
    if op != "forget":
        out["scope"] = [] if scope is None else scope
    if value is not None:
        out["value"] = value
    return out


class Cli(unittest.TestCase):
    def run_cli(self, args, stdin=None):
        return subprocess.run(
            [sys.executable, str(CLI), *map(str, args)],
            input=stdin,
            text=True,
            capture_output=True,
            check=False,
        )

    def apply(self, folder, item):
        result = self.run_cli(["apply", folder], json.dumps(item))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "", result.stderr)
        return json.loads(result.stdout)

    def test_replay_only_returns_final_read(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            path = pathlib.Path(folder) / "events.json"
            path.write_text(
                json.dumps(
                    {
                        "events": [
                            event(1, "set", scope=["team"], value="English"),
                            event(2, "read", scope=["team"]),
                        ]
                    }
                ),
                encoding="utf-8",
            )
            result = self.run_cli(["replay", path])
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                json.loads(result.stdout),
                {"decision": "use", "value": "English", "evidence": [1]},
            )
            self.assertEqual(
                [p.name for p in pathlib.Path(folder).iterdir()], ["events.json"]
            )

    def test_restart_and_forget_remove_old_value(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            self.assertEqual(
                self.apply(folder, event(1, "set", scope=["work"], value="English")),
                {"ok": True, "clock": 1},
            )
            self.assertEqual(
                self.apply(folder, event(2, "read", scope=["work"])),
                {"decision": "use", "value": "English", "evidence": [1]},
            )
            self.assertEqual(
                self.apply(folder, event(3, "forget")), {"ok": True, "clock": 3}
            )
            self.assertEqual(
                self.apply(folder, event(4, "read", scope=["work"])),
                {"decision": "ask", "value": None, "evidence": []},
            )
            state = json.loads((pathlib.Path(folder) / "state.json").read_text())
            self.assertEqual(state["clock"], 4)
            self.assertNotIn("English", json.dumps(state))
            self.assertEqual(
                [p.name for p in pathlib.Path(folder).iterdir()], ["state.json"]
            )

    def test_bad_state_duplicate_json_and_nonfinite_fail_closed(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            state = pathlib.Path(folder) / "state.json"
            state.write_text("{broken", encoding="utf-8")
            result = self.run_cli(["apply", folder], json.dumps(event(1, "read")))
            self.assertEqual(result.returncode, 2)
            self.assertEqual(state.read_text(), "{broken")
            state.unlink()
            duplicate = '{"id":1,"op":"read","key":"language","key":"other","scope":[]}'
            self.assertEqual(self.run_cli(["apply", folder], duplicate).returncode, 2)
            self.assertFalse(state.exists())
            replay = pathlib.Path(folder) / "events.json"
            replay.write_text(
                '{"events":[{"id":NaN,"op":"read","key":"language","scope":[]}]}',
                encoding="utf-8",
            )
            self.assertEqual(self.run_cli(["replay", replay]).returncode, 2)

    def test_replay_requires_final_read_and_boundary_rejects_extra_entries(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            replay = pathlib.Path(folder) / "events.json"
            replay.write_text(
                json.dumps({"events": [event(1, "read"), event(2, "set", value="x")]}),
                encoding="utf-8",
            )
            self.assertEqual(self.run_cli(["replay", replay]).returncode, 2)
            memory = pathlib.Path(folder) / "memory"
            memory.mkdir(mode=0o700)
            (memory / "unexpected").write_text("keep", encoding="utf-8")
            result = self.run_cli(["apply", memory], json.dumps(event(1, "read")))
            self.assertEqual(result.returncode, 2)
            self.assertTrue((memory / "unexpected").exists())
            alias = pathlib.Path(folder) / "alias"
            alias.symlink_to(memory, target_is_directory=True)
            self.assertEqual(
                self.run_cli(["apply", alias], json.dumps(event(1, "read"))).returncode,
                2,
            )

    def test_concurrent_same_clock_has_one_commit(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            processes = []
            for value in ("English", "中文"):
                p = subprocess.Popen(
                    [sys.executable, str(CLI), "apply", folder],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )
                processes.append((p, json.dumps(event(1, "set", value=value))))

            def finish(pair):
                p, payload = pair
                return (*p.communicate(input=payload, timeout=10), p.returncode)

            with ThreadPoolExecutor(2) as pool:
                results = list(pool.map(finish, processes))
            self.assertEqual(sum(code == 0 for _, _, code in results), 1)
            self.assertEqual(sum(code == 2 for _, _, code in results), 1)
            state = json.loads((pathlib.Path(folder) / "state.json").read_text())
            self.assertEqual(state["clock"], 1)
            self.assertEqual(len(state["entries"]), 1)


if __name__ == "__main__":
    unittest.main()
