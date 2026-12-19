"""Post-study integration check. Reopen the real store for every synthetic event."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "eval/data"
CLI = ROOT / "skills/scope-memory/scripts/scope_memory.py"
sys.path.insert(0, str(ROOT / "eval"))
from reference import reference


def check():
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    tasks = json.loads((DATA / "questions.json").read_text(encoding="utf-8"))
    gold = json.loads((DATA / "gold.json").read_text(encoding="utf-8"))
    operations = reads = erasures = 0
    for case, task in tasks.items():
        with tempfile.TemporaryDirectory() as d:
            store = Path(d).resolve() / "state"
            history = []
            for event in task["events"]:
                history.append(event)
                result = json.loads(
                    subprocess.check_output(
                        [sys.executable, "-B", str(CLI), "apply", str(store)],
                        input=json.dumps(event).encode(),
                        timeout=10,
                    )
                )
                operations += 1
                path = store / "state.json"
                assert list(store.iterdir()) == [path]
                state = json.loads(path.read_bytes())
                assert state["clock"] == event["id"]
                if event["op"] == "read":
                    assert result == reference(history), (case, event["id"])
                    reads += 1
                else:
                    assert result == dict(ok=True, clock=event["id"])
                if event["op"] == "forget":
                    assert not any(
                        row["key"] == event["key"] for row in state["entries"]
                    )
                    erasures += 1
            assert result == gold[case]["answer"], case
    print(
        f"{len(tasks)} histories, {operations} processes, {reads} reads, {erasures} forget events."
    )


if __name__ == "__main__":
    check()
