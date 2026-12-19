"""Blind scoring uses only case IDs, opaque reply tags, replies and frozen references."""

import json
from collections import Counter
from pathlib import Path


def pairs(items):
    d = dict(items)
    if len(d) != len(items):
        raise ValueError("duplicate JSON keys")
    return d


def score(raw, reference):
    try:
        actual = json.loads(raw, object_pairs_hook=pairs)
    except (ValueError, RecursionError):
        actual = None
    if type(actual) is not dict:
        actual = {}
    goal = reference["answer"]
    e = actual.get("evidence")
    checks = dict(
        schema=set(actual) == set(goal),
        decision=actual.get("decision") == goal["decision"],
        value="value" in actual and actual["value"] == goal["value"],
        evidence=type(e) is list
        and all(type(i) is int for i in e)
        and e == goal["evidence"],
    )
    return {"pass": all(checks.values()), "checks": checks}


def grade(rows, gold):
    assert Counter(r["case"] for r in rows) == Counter({k: 3 for k in gold})
    assert all(set(r) == {"tag", "case", "raw"} for r in rows)
    assert len({r["tag"] for r in rows}) == len(rows)
    return {r["tag"]: score(r["raw"], gold[r["case"]]) for r in rows}


if __name__ == "__main__":
    root = Path(__file__).resolve().parent / "data"

    def load(name):
        return json.loads((root / name).read_text(encoding="utf-8"))

    print(
        json.dumps(
            grade(load("masked.json"), load("gold.json")), sort_keys=True, indent=2
        )
    )
