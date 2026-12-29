"""Configuration tests, separate from the mandatory live probe and controls."""

import json
import subprocess as sp
import tempfile
import unittest
from pathlib import Path

from tools.e44c import HERE, oci


class Isolation(unittest.TestCase):
    def test_judge_configuration(self):
        conf = oci.config("judge", {"defaultAction": "SCMP_ACT_ERRNO"})
        p = conf["process"]
        self.assertEqual(p["user"], {"uid": 65534, "gid": 65534})
        self.assertTrue(p["noNewPrivileges"])
        self.assertTrue(all(not v for v in p["capabilities"].values()))
        self.assertEqual(p["cwd"], "/work")
        self.assertTrue(conf["root"]["readonly"])
        self.assertEqual(
            {x["type"] for x in conf["linux"]["namespaces"]},
            {"network", "mount", "uts", "ipc", "pid", "cgroup"},
        )
        self.assertFalse(any(m["type"] == "bind" for m in conf["mounts"]))
        self.assertTrue(
            all(
                m["type"] == "tmpfs"
                for m in conf["mounts"]
                if m["destination"] in ("/tmp", "/work")
            )
        )
        self.assertEqual(conf["linux"]["resources"]["pids"]["limit"], 64)
        self.assertLessEqual(
            conf["linux"]["resources"]["memory"]["limit"], 1536 * 1024**2
        )
        self.assertEqual(conf["linux"]["resources"]["cpu"]["cpus"], "2")
        self.assertNotIn("oracle", json.dumps(conf))
        self.assertNotIn("artifacts", json.dumps(conf))

    def test_deployment(self):
        for step in ("capture", "build", "check"):
            conf = oci.config(step, {})
            self.assertTrue(conf["root"]["readonly"])
            self.assertNotEqual(
                conf["root"]["path"], oci.config("judge", {})["root"]["path"]
            )
            (artifacts,) = [m for m in conf["mounts"] if m["type"] == "bind"]
            self.assertIn("rw" if step == "build" else "ro", artifacts["options"])
            self.assertIn("tools.e44c.workers", conf["process"]["args"])
        with self.assertRaises(ValueError):
            oci.config("unknown", {})
        with tempfile.TemporaryDirectory() as d:
            bad = Path(d) / "profile.json"
            bad.write_text('{"defaultAction":"SCMP_ACT_ALLOW"}')
            with self.assertRaises(ValueError):
                oci.seccomp(bad)
        for f in HERE.glob("*.sh"):
            sp.run(["bash", "-n", f], check=True)
        judge = (HERE / "judge-once").read_text()
        compile(judge, "judge-once", "exec")
        installer = (HERE / "install.sh").read_text()
        for text in (judge, installer):
            self.assertIn("labqueue*.service", text)
        compile(
            installer.split("python3 -IB - <<'PY'\n")[1].split("\nPY\n")[0],
            "install.sh",
            "exec",
        )

    def test_no_proof_work(self):
        text = (HERE / "libraries.sh").read_text()
        self.assertIn("--output_groups=code", text)
        self.assertNotIn("verdict", text)
        self.assertNotIn("theorem", text)
