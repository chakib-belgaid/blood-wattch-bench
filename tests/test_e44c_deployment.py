"""The fourth row is the registered LoRA on exactly the original Inkling weights."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.e44b import deployment as original
from tools.e44c import deployment as llm
from tools.e44c import replay, workload


class Deployment(unittest.TestCase):
    def test_matched_sampling_and_adapter(self):
        for task, lang in workload.order(4401, agent=True):
            user = [{"role": "user", "content": workload.question(task, lang)}]
            a, b = (llm.request(key, user, 4401) for key in ("inkling", "thinkingless"))
            self.assertNotEqual(a.pop("model"), b.pop("model"))
            self.assertEqual(a, b)
        self.assertEqual(original.ORDER, ["qwen4", "glimmer", "inkling"])
        self.assertNotIn("thinkingless", original.MODELS)
        for key in llm.ORDER:
            cmd = llm.identity(key)["command"]
            self.assertEqual(cmd.count("--lora"), int(key == "thinkingless"))
            self.assertEqual(
                llm.MODELS[key]["sha256"], original.MODELS[llm.base(key)]["sha256"]
            )
        self.assertEqual(
            llm.identity("thinkingless")["command"][-2:],
            ["--lora", "thinkingless_lora.gguf"],
        )

    def test_fail_closed_on_unexpected_scale_identity_or_base_adapter(self):
        entry = {"id": 0, "path": str(llm.ADAPTER_FILE), "scale": 1.0}
        with (
            patch.object(llm, "digest", return_value=llm.ADAPTER["sha256"]),
            patch.object(llm, "http_json", return_value=[entry]),
        ):
            self.assertEqual(
                llm.adapters("thinkingless", None),
                llm.expected_adapters("thinkingless"),
            )
            with self.assertRaises(ValueError):
                llm.adapters("inkling", None)
        for items in (
            [],
            [entry, entry],
            [dict(entry, scale=0)],
            [dict(entry, path="control.gguf")],
        ):
            with (
                patch.object(llm, "digest", return_value=llm.ADAPTER["sha256"]),
                patch.object(llm, "http_json", return_value=items),
                self.assertRaises(ValueError),
            ):
                llm.adapters("thinkingless", None)
        with (
            patch.object(llm, "digest", return_value="wrong"),
            patch.object(llm, "http_json", return_value=[entry]),
            self.assertRaises(ValueError),
        ):
            llm.adapters("thinkingless", None)

    def test_paired_rotation(self):
        blocks = list(workload.groups())
        self.assertEqual(len(blocks), 12)
        for k in llm.ORDER:
            self.assertEqual(
                len({pos % 4 for pos, (_, key) in enumerate(blocks) if key == k}), 3
            )
        directions = []
        for seed in workload.SEEDS:
            keys = [key for s, key in blocks if s == seed]
            directions.append(keys.index("thinkingless") - keys.index("inkling"))
        self.assertEqual(directions, [1, -1, 1])

    def test_archive_roundtrip_all_twelve_blocks(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            for s, k in workload.groups():
                root = base / "raw" / f"{s}-{k}"
                (root / "agent").mkdir(parents=True)
                (root / "verification").mkdir()
                (root / "agent" / "start.json").write_text(
                    json.dumps({"seed": s, "key": k})
                )
                (root / "agent" / "server.log").write_text("excluded")
            with patch("builtins.print"):
                replay.transfer(base / "raw", base / "pack", True)
                replay.transfer(base / "pack", base / "replay", False)
            self.assertEqual(
                len(list((base / "replay").glob("*/agent/start.json"))), 12
            )
            self.assertFalse(list((base / "replay").rglob("server.log")))
            self.assertTrue((base / "replay/4403-thinkingless/verification").is_dir())
