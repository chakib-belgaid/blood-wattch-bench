"""The public follow-up keeps the judged answer and omits private reasoning."""

import hashlib
import json
import tarfile
import unittest
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "results/e44b"


class PublicEvidence(unittest.TestCase):
    def test_published_replies(self):
        manifest = json.loads((OUT / "public-export.json").read_bytes())
        changed = manifest["files"]
        replies = removed = warmups = 0
        for path in sorted((OUT / "evidence").glob("*/agent.tar.gz")):
            block = path.parent.name
            with tarfile.open(path) as archive:
                for member in archive:
                    data = archive.extractfile(member).read()
                    self.assertNotIn(b"reasoning_content", data)
                    warm = member.name == "agent/warm.json"
                    if not (warm or member.name.startswith("agent/cells/")):
                        continue
                    record = json.loads(data)
                    rows = record if warm else record["attempts"]
                    messages = [
                        a["reply"]["choices"][0]["message"]
                        for a in rows
                        if "reply" in a
                    ]
                    for msg in messages:
                        self.assertEqual(set(msg), {"content", "role"})
                    if not warm:
                        replies += len(messages)
                    if block.endswith("-qwen4"):
                        continue
                    entry = changed.pop(f"{block}/{member.name}")
                    self.assertEqual(len(messages), entry["fields_removed"])
                    self.assertRegex(entry["original_sha256"], r"^[0-9a-f]{64}$")
                    self.assertNotEqual(
                        entry["original_sha256"], hashlib.sha256(data).hexdigest()
                    )
                    if warm:
                        warmups += len(messages)
                    else:
                        removed += len(messages)
        self.assertEqual(changed, {})
        # One of the 202 attempts timed out before a reply arrived.
        self.assertEqual((replies, removed, warmups), (201, 124, 12))
