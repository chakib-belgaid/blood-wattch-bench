"""The six-language export drops reasoning text and accounts for every frozen input."""

import copy
import hashlib
import json
import tarfile
import unittest

from tools import six_languages as six

# isort: split
from audit import load


def messages(rows):
    return [a["reply"]["choices"][0]["message"] for a in rows]


class Export(unittest.TestCase):
    def test_replies(self):
        changed = load(six.LEDGER)["files"]
        controls = load(six.PREFLIGHT / "model-controls.json")
        found = [m for c in controls.values() for m in messages([*c["warm"], c])]
        entry = changed.pop("preflight/model-controls.json")
        self.assertEqual((len(found), entry["fields_removed"]), (12, 9))
        replies = removed = warmups = 0
        archives = sorted((six.RESULTS / "evidence/agents").glob("*/agent.tar.gz"))
        self.assertEqual(len(archives), 12)
        for path in archives:
            block = path.parent.name
            with tarfile.open(path) as archive:
                for member in archive:
                    data = archive.extractfile(member).read()
                    self.assertNotIn(b"reasoning_content", data)
                    warm = member.name == "agent/warm.json"
                    if not (warm or member.name.startswith("agent/cells/")):
                        continue
                    record = json.loads(data)
                    group = messages(record if warm else record["attempts"])
                    found.extend(group)
                    if not warm:
                        replies += len(group)
                    if block.endswith("-qwen4"):
                        continue
                    entry = changed.pop(f"{block}/{member.name}")
                    self.assertEqual(entry["fields_removed"], len(group))
                    self.assertNotEqual(
                        entry["original_sha256"], hashlib.sha256(data).hexdigest()
                    )
                    if warm:
                        warmups += len(group)
                    else:
                        removed += len(group)
        self.assertEqual(changed, {})
        self.assertEqual((replies, removed, warmups), (349, 249, 18))
        for message in found:
            self.assertEqual(set(message), {"content", "role"})

    def test_inputs(self):
        record, ledger = load(six.plan.RECEIPT), load(six.LEDGER)
        six.check_inputs(record, ledger)
        with self.assertRaisesRegex(ValueError, "receipt"):
            six.check_inputs({**record, "target": "0" * 64}, ledger)
        for group in ("changed", "withheld"):
            for name in ledger["method_inputs"][group]:
                bad = copy.deepcopy(ledger)
                bad["method_inputs"][group][name]["original_sha256"] = "0" * 64
                with self.assertRaisesRegex(ValueError, "ledger"):
                    six.check_inputs(record, bad)
        bad = copy.deepcopy(ledger)
        del bad["method_inputs"]["changed"]["experiments/exp44c.md"]
        with self.assertRaisesRegex(ValueError, "changed input"):
            six.check_inputs(record, bad)

    def test_public_identity(self):
        target = load(six.PREFLIGHT / "target.json")
        worker = load(six.PREFLIGHT / "worker-run.json")
        self.assertRegex(target["boot_id"], r"^sha256:[0-9a-f]{64}$")
        self.assertEqual(worker["index"]["system"]["boot_id"], target["boot_id"])
        self.assertEqual(six.plan.judge.SSH[-1], "benchmark-judge.invalid")

    def test_exported_inputs_are_still_checked(self):
        receipt, ledger = load(six.plan.RECEIPT), load(six.LEDGER)
        for group in (ledger["method_inputs"]["changed"], ledger["receipts"]):
            for name, item in group.items():
                with self.subTest(path=name):
                    self.assertRegex(item["original_sha256"], r"^[0-9a-f]{64}$")
                    self.assertNotEqual(item["original_sha256"], item["public_sha256"])
                    saved = item["public_sha256"]
                    item["public_sha256"] = "0" * 64
                    with self.assertRaisesRegex(ValueError, "changed export"):
                        six.check_inputs(receipt, ledger)
                    item["public_sha256"] = saved
