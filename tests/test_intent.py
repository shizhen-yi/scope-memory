import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "eval/intent"
spec = importlib.util.spec_from_file_location("intent", HERE / "score.py")
intent = importlib.util.module_from_spec(spec)
spec.loader.exec_module(intent)


class IntentTests(unittest.TestCase):
    def setUp(self):
        self.key = intent.load(HERE / "answer-key.json")
        self.answers = {i: label for i, (_, label) in self.key.items()}

    def test_inputs_and_key(self):
        rows = [json.loads(line) for line in (HERE / "cases.jsonl").read_text(encoding="utf8").splitlines()]
        self.assertEqual(Counter(r["id"] for r in rows), Counter(intent.IDS))
        self.assertEqual(len({r["message"] for r in rows}), 16)
        self.assertTrue(all(set(r) == {"id", "message"} for r in rows))
        self.assertEqual(set(self.answers.values()), intent.LABELS)
        self.assertEqual(Counter(x[0] for x in self.key.values()), {n: 2 for n in range(1, 9)})
        for group in range(1, 9):
            self.assertEqual(len({label for n, label in self.key.values() if group == n}), 2)

    def test_all_correct(self):
        result = intent.score(dict(reversed(list(self.answers.items()))))
        self.assertEqual((result["correct"], result["pairs_correct"]), (16, 8))
        self.assertEqual(result["different_reads"], 0)
        self.assertEqual(result["mistakes"], [])

    def test_example(self):
        result = intent.score(intent.load(HERE / "example.json"))
        self.assertEqual((result["correct"], result["pairs_correct"]), (12, 4))
        self.assertEqual(result["different_reads"], 8)
        self.assertEqual(result["unrequested_changes"], ["s10", "s16"])
        self.assertEqual(result["mistakes"][0]["changed"], ["studio_later"])

    def test_read_equivalence_does_not_excuse_an_action_error(self):
        result = intent.score(dict(self.answers, s03="skip"))
        self.assertEqual(result["different_reads"], 0)
        self.assertEqual(result["correct"], 15)
        self.assertEqual(result["unrequested_changes"], [])

    def test_two_wrong_in_one_pair(self):
        result = intent.score(dict(self.answers, s04="studio_default", s15="studio_once"))
        self.assertEqual((result["correct"], result["pairs_correct"]), (14, 7))
        self.assertEqual(result["different_reads"], 2)

    def test_withdraw_is_not_forget(self):
        reply = intent.replay("withdraw_studio")
        self.assertEqual([v for _, v in reply], ["Chinese", "Chinese", "Spanish", "Chinese"])
        self.assertEqual(intent.replay("forget"), [("ask", None)] * 4)

    def test_bad_input_produces_no_score_or_private_text(self):
        for raw in (b'{"s01":"skip","s01":"private"}', b'{}', b'\xff',
                    b"[" * 1200 + b"]" * 1200, b" " * 16385,
                    json.dumps(dict(self.answers, s04=[])).encode(),
                    json.dumps(dict(self.answers, s01="private")).encode(),
                    json.dumps(dict(self.answers, s17="skip")).encode()):
            with self.subTest(length=len(raw)), tempfile.TemporaryDirectory() as d:
                path = Path(d) / "private"
                path.write_bytes(raw)
                p = subprocess.run(
                    [sys.executable, "-I", "-B", str(HERE / "score.py"), str(path)],
                    cwd=d, capture_output=True, timeout=10,
                )
                self.assertEqual(p.returncode, 2)
                self.assertFalse(p.stdout)
                self.assertNotIn(b"private", p.stderr)
                self.assertNotIn(b"Traceback", p.stderr)
