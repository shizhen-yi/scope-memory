"""Score proposal labels and replay their effects without opening a user store."""
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location(
    "intent_core", HERE.parents[1] / "skills/scope-memory/scripts/memory_core.py"
)
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)

KEEP = {"skip", "clarify"}
UPDATES = {
    "studio_once": {"op": "once", "scope": ["studio"], "value": "English"},
    "studio_default": {"op": "set", "scope": ["studio"], "value": "English"},
    "news_default": {"op": "set", "scope": ["news"], "value": "English"},
    "global_default": {"op": "set", "scope": [], "value": "English"},
    "withdraw_studio": {"op": "withdraw", "scope": ["studio"]},
    "forget": {"op": "forget"},
}
LABELS = KEEP.union(UPDATES)
READS = (
    ("studio_next", ["studio"]),
    ("studio_later", ["studio"]),
    ("news", ["news"]),
    ("fallback", []),
)
IDS = {f"s{i:02d}" for i in range(1, 17)}


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate ID")
        result[key] = value
    return result


def load(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(16_385)
    if len(raw) > 16_384:
        raise ValueError("file too large")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique)


def replay(action):
    """Start fresh for each answer. Compare decisions and values, not event IDs."""
    if action not in LABELS:
        raise ValueError("unknown label")
    events = [
        {"op": "set", "scope": [], "value": "Chinese"},
        {"op": "set", "scope": ["studio"], "value": "French"},
        {"op": "set", "scope": ["news"], "value": "Spanish"},
    ]
    if action in UPDATES:
        events.append(UPDATES[action])
    events.extend({"op": "read", "scope": scope} for _, scope in READS)
    state = core.empty()
    replies = []
    for i, event in enumerate(events, 1):
        state, reply = core.step(state, dict(event, id=i, key="report_language"))
        if reply is not None:
            replies.append((reply["decision"], reply["value"]))
    return replies


def score(predictions):
    key = load(HERE / "answer-key.json")
    if not isinstance(predictions, dict) or set(predictions) != IDS or set(key) != IDS:
        raise ValueError("incomplete answer set")
    groups = set()
    wrong = []
    unsolicited = []
    for ident in sorted(IDS):
        group, expected = key[ident]
        actual = predictions[ident]
        if not isinstance(actual, str) or actual not in LABELS:
            raise ValueError("unknown label")
        wanted, predicted = replay(expected), replay(actual)
        if actual == expected:
            continue
        groups.add(group)
        if expected in KEEP and actual in UPDATES:
            unsolicited.append(ident)
        changed = [
            name
            for (name, _), a, b in zip(READS, wanted, predicted)
            if a != b
        ]
        wrong.append(dict(id=ident, expected=expected, proposed=actual, changed=changed))
    return {
        "correct": len(IDS) - len(wrong),
        "cases": len(IDS),
        "pairs_correct": 8 - len(groups),
        "pairs": 8,
        "unrequested_changes": unsolicited,
        "different_reads": sum(len(item["changed"]) for item in wrong),
        "reads": len(READS) * len(IDS),
        "mistakes": wrong,
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python3 score.py predictions.json")
    try:
        print(json.dumps(score(load(sys.argv[1])), indent=2))
    except (OSError, ValueError, RecursionError):
        print("Expected s01 through s16 once each, with one allowed label per ID. "
              "Use UTF-8 JSON up to 16 KiB.", file=sys.stderr)
        sys.exit(2)
