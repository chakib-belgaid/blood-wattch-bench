"""Regression corpus includes the actual 81 model answers, never run on the host."""

import hashlib
import json
import os
import sys
import tarfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.e44b import ROOT, source

sys.path.insert(0, str(ROOT / "scripts"))
from e44_parser import verify
from grader import MAX_BYTES, image_id
from grader import extract as original
from tasks import CARDS

EVIDENCE = ROOT / "results/e44"


def corpus():
    with tarfile.open(EVIDENCE / "evidence/agent.tar.gz") as archive:
        for member in archive:
            if member.name.startswith("agent/cells/"):
                trial = json.load(archive.extractfile(member))
                for i, a in enumerate(trial["attempts"], 1):
                    yield (
                        f"{Path(member.name).stem}-{i}",
                        a["reply"]["choices"][0]["message"]["content"],
                        trial["labels"],
                    )


class Source(unittest.TestCase):
    def test_signatures_and_common_fences(self):
        for lang, (signature, _) in CARDS.items():
            code = signature + (
                " {\n    0\n}" if lang != "python" else ":\n    return 0"
            )
            for tag in ("", "\n", "C++ \r\n", lang + "\n"):
                self.assertEqual(source.extract(f"```{tag}{code}\n```"), code)
            self.assertEqual(source.extract(code), code)
        one_line = "function solve(xs) { return 0; }"
        self.assertEqual(source.extract(f"```{one_line}```"), one_line)
        self.assertEqual(
            source.extract("Intro\n```python\ndef f(): return 1\n```\nEnd"),
            "def f(): return 1",
        )

    def test_preserve_single_word_declarations(self):
        for code in (
            "uint64_t\nsolve(const vector<uint64_t>& xs) { return 0; }",
            "fn\nsolve(xs: &[u64]) -> u64 { 0 }",
            "priv\nfn solve(xs: Vec<u64>) -> u64 { 0 }",
            "function\nsolve(xs) { return 0; }",
        ):
            self.assertEqual(source.extract(f"```{code}\n```"), code)

    def test_reject_ambiguous_malformed_or_oversize(self):
        block = "```cpp\nint x;\n```"
        for raw in (
            "",
            "  ",
            "```cpp\nint x;",
            "```\n```",
            "```blood```",
            block + "\n" + block,
            "`" + block + "`",
            "```\0\ncode\n```",
            "x" * (MAX_BYTES + 1),
            "```x " + "é" * (MAX_BYTES // 2) + "\ny\n```",
        ):
            with self.subTest(raw=raw[:30]), patch.object(source, "sandbox") as judge:
                self.assertIsNone(source.extract(raw))
                self.assertEqual(
                    source.evaluate(None, "cpp", "backlog", raw)["verdict"], "format"
                )
                judge.assert_not_called()
        self.assertEqual(source.extract("a" * MAX_BYTES), "a" * MAX_BYTES)

    def test_all_frozen_replies(self):
        data = {name: raw for name, raw, _ in corpus()}
        self.assertEqual(len(data), 81)
        changed = {
            name: source.extract(raw)
            for name, raw in data.items()
            if original(raw) != source.extract(raw)
        }
        audited = {
            p.stem: json.loads(p.read_bytes())["sha256"]
            for p in (EVIDENCE / "parser").glob("44*.json")
        }
        self.assertEqual(len(audited), 9)
        self.assertEqual(
            {
                name: hashlib.sha256(code.encode()).hexdigest()
                for name, code in changed.items()
            },
            audited,
        )
        for seed in (4401, 4402):
            key = f"{seed}-backlog-blood"
            self.assertEqual(changed[key + "-1"], original(data[key + "-3"]))

    @unittest.skipUnless(os.getenv("E44B_DOCKER"), "needs the pinned sandbox image")
    def test_regrade_changed_submissions(self):
        image = image_id()
        checked = 0
        passed = []
        for name, raw, labels in corpus():
            code = source.extract(raw)
            if code == original(raw):
                continue
            record = json.loads((EVIDENCE / f"parser/{name}.json").read_bytes())
            self.assertEqual(image, record["image"])
            task, lang = labels["task"], labels["language"]
            result = source.evaluate(image, lang, task, raw)
            self.assertEqual(result["source"], code)
            self.assertEqual(result["stage"], record["result"]["stage"])
            if result["verdict"] == "pass":
                passed.append(name)
                cases = verify.challenge(task)
                extra = source.sandbox(image, lang, code, cases)
                self.assertEqual(
                    extra["output"].splitlines(),
                    [str(verify.alternate(task, x)) for x in cases],
                )
            else:
                self.assertEqual(result["verdict"], "compile")
            checked += 1
        self.assertEqual(checked, 9)
        self.assertEqual(
            sorted(passed), ["4401-backlog-blood-1", "4402-backlog-blood-1"]
        )
