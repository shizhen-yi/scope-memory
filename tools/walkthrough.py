"""Generate both branches of the public example via separate CLI processes."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "skills/scope-memory/scripts/scope_memory.py"


def run(mode):
    stages = []
    with tempfile.TemporaryDirectory() as tmp:
        store = Path(tmp).resolve() / "example"
        actions = [
            [("set", [], "Chinese"), ("read", ["studio"])],
            [(mode, ["studio"], "English"), ("read", ["studio"])],
            [("read", ["studio"])],
            [("read", ["news"])],
            [
                ("set", ["studio"], "English"),
                ("conflict", ["studio"], "Spanish"),
                ("read", ["studio", "digest"]),
            ],
            [("withdraw", ["studio"]), ("read", ["studio"])],
            [("forget",), ("read", ["studio"])],
        ]
        clock = 0
        for group in actions:
            events = []
            for action in group:
                clock += 1
                item = dict(id=clock, op=action[0], key="report_language")
                if len(action) > 1:
                    item["scope"] = action[1]
                if len(action) > 2:
                    item["value"] = action[2]
                events.append(item)
                result = json.loads(
                    subprocess.check_output(
                        [sys.executable, "-B", str(CLI), "apply", str(store)],
                        input=json.dumps(item).encode(),
                        timeout=10,
                    )
                )
            state = json.loads((store / "state.json").read_bytes())
            assert state["clock"] == clock
            stages.append(
                dict(
                    events=events,
                    result=result,
                    active=[x["id"] for x in state["entries"]],
                )
            )
        assert state == {"clock": 13, "entries": []}
        assert [x["result"]["evidence"] for x in stages] == [
            [1],
            [3],
            [1 if mode == "once" else 3],
            [1],
            [7, 8],
            [1],
            [],
        ]
        assert [x["result"]["decision"] for x in stages] == ["use"] * 4 + [
            "clarify",
            "use",
            "ask",
        ]
    return stages


if __name__ == "__main__":
    print(json.dumps({mode: run(mode) for mode in ("once", "set")}, indent=2))
