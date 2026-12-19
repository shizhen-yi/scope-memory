"""Validate frozen fixtures, reconstruct all user prompts, re-grade, then unmask."""

import sys
from unittest.mock import patch
from zipfile import ZipFile
import json
import hashlib
import tempfile
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "eval/data"
sys.path.insert(0, str(ROOT / "eval"))
import prompts
from prompts import helper, prompt, ARMS
from reference import reference
from score import grade


def load(name):
    return json.loads((DATA / (name + ".json")).read_text(encoding="utf-8"))


def sha(payload):
    return hashlib.sha256(payload).hexdigest()


def verify():
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    # The original user messages included the full Skill instructions.
    # Reconstruct those exact bytes even when the shipping Skill changes.
    archive = DATA / "scope-memory-1.0.0.zip"
    assert sha(archive.read_bytes()) == "0053ce9260a574937d6736745bb2e96519c466b06d16d0b4b507fbc6f4d1e4c8"
    with tempfile.TemporaryDirectory() as directory, ZipFile(archive) as snapshot:
        skill = Path(directory) / "scope-memory"
        for name, digest in load("freeze").items():
            if name.startswith("skills/scope-memory/"):
                member = name.split("/", 2)[2]
                data = snapshot.read(member)
                assert sha(data) == digest, name
                path = skill / member
                assert path.resolve().is_relative_to(skill.resolve())
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            else:
                assert sha((ROOT / name).read_bytes()) == digest, name
        with patch.object(prompts, "SKILL", skill), patch.object(
            prompts, "CLI", skill / "scripts/scope_memory.py"
        ):
            return verify_study()


def verify_study():
    questions, gold, rows = load("questions"), load("gold"), load("masked")
    assert (
        set(gold)
        == set(questions)
        == {f"{i:02}{variant}" for i in range(1, 13) for variant in "AB"}
    )
    for key, item in questions.items():
        events = item["events"]
        assert reference(events) == gold[key]["answer"]
        if key.endswith("A"):
            other = key[:2] + "B"
            alt = questions[other]["events"]
            assert (
                events[-1] == alt[-1]
                and len(events) == len(alt)
                and sum(x != y for x, y in zip(events, alt)) == 1
            )
            assert any(
                gold[key]["answer"][k] != gold[other]["answer"][k]
                for k in ["decision", "value"]
            )
    grades = grade(rows, gold)
    assert grades == load("grades")
    keys = load("key")
    assert set(keys) == set(grades)
    grouped = {a: {} for a in ARMS}
    with tempfile.TemporaryDirectory() as d:
        for row in rows:
            k, tag = row["case"], row["tag"]
            item = questions[k]
            arm = keys[tag]["arm"]
            assert k not in grouped[arm]
            local = helper(item, Path(d) / "input.json") if arm == "scoped" else None
            if arm == "scoped":
                # Compare today's executable with the historical one on each case.
                current = ROOT / "skills/scope-memory/scripts/scope_memory.py"
                with patch.object(prompts, "CLI", current):
                    assert helper(item, Path(d) / "current.json") == local, k
            message = prompt(item, arm, local).encode()
            assert sha(message) == keys[tag]["prompt"]
            try:
                answer = json.loads(row["raw"])
            except ValueError:
                answer = None
            if not isinstance(answer, dict):
                answer = {}
            expected = gold[k]["answer"]
            uses = answer.get("decision") == "use"
            wanted = expected["decision"] == "use"
            grouped[arm][k] = {
                "pass": grades[tag]["pass"],
                "decision": grades[tag]["checks"]["decision"],
                "wrong_use": uses
                and (not wanted or answer.get("value") != expected["value"]),
                "missed": wanted and not uses,
                "extra_questions": wanted
                and answer.get("decision") in ("ask", "clarify"),
                "input_bytes": len(message),
            }
    summary = {}
    for arm, by_case in grouped.items():
        assert set(by_case) == set(questions)
        totals = Counter()
        for row in by_case.values():
            totals.update(row)
        totals["pairs"] = sum(
            all(by_case[f"{i:02}{s}"]["pass"] for s in "AB") for i in range(1, 13)
        )
        summary[arm] = dict(totals)
    return summary


if __name__ == "__main__":
    result = verify()
    assert result == load("summary")
    for arm, x in result.items():
        print(
            f"{arm:7} {x['pass']:2}/24 exact  {x['pairs']:2}/12 pairs  {x['wrong_use']} wrong uses"
        )
    print("Current CLI agrees with the frozen CLI on all 24 cases.")
    print("Verified 72 user prompts, replies and grades.")
