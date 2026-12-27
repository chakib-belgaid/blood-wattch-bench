"""Public-facing copies must not contain local runtimes or credentials."""

import subprocess
import unittest
from pathlib import Path


class Repository(unittest.TestCase):
    def test_portable(self):
        names = subprocess.check_output(["git", "ls-files", "-z"]).decode().split("\0")
        for name in filter(None, names):
            path = Path(name)
            with self.subTest(path=name):
                self.assertNotIn(path.name, {".log.md", ".env", ".DS_Store"})
                self.assertNotIn(path.suffix, {".gguf", ".pem", ".key", ".safetensors"})
                self.assertFalse({"out", "target", "__pycache__"} & set(path.parts))
                if path.suffix in {".md", ".csv", ".log", ".txt", ".json", ".jsonl"}:
                    text = path.read_text()
                    self.assertNotIn("/Users/", text)
                    self.assertNotIn("-----BEGIN PRIVATE KEY", text)
