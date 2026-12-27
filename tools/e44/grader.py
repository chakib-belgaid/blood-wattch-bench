"""Model answers are data on the host. Compile and execute inside a fresh sandbox."""

import json
import re
import subprocess as sp
import uuid
from pathlib import Path

from audit import require
from meter import now
from tasks import PUBLIC, oracle, suite

JUDGE = Path(__file__).resolve().parent / "judge"
IMAGE = "wattch-e44-judge:v1"
MAX_BYTES = 16384
# Each harness reads a line with a length followed by that many nonnegative integers.
WRAP = {
    "rust": (
        "use std::io::{self, BufRead};\n",
        """
fn main() {
    for line in io::stdin().lock().lines() {
        let line = line.unwrap();
        let xs: Vec<u64> = line.split_whitespace().skip(1).map(|s| s.parse().unwrap()).collect();
        println!("{}", solve(&xs));
    }
}
""",
    ),
    "cpp": (
        "#include <bits/stdc++.h>\nusing namespace std;\n",
        """
int main() {
    size_t n;
    while (cin >> n) {
        vector<uint64_t> xs(n);
        for (auto& x : xs) cin >> x;
        cout << solve(xs) << '\\n';
    }
}
""",
    ),
    "python": (
        "",
        """
import sys
for line in sys.stdin:
    print(solve([int(x) for x in line.split()[1:]]))
""",
    ),
    "js": (
        '"use strict";\n',
        """
for (const line of require("node:fs").readFileSync(0,"utf8").trim().split("\\n")) {
    console.log(solve(line.split(" ").slice(1).map(Number)));
}
""",
    ),
    "blood": (
        "namespace judge\n",
        """
pub fn main() needs { std.sys.Stdio } fails { std.sys.IoError, std.Malformed, std.Overflow } {
    let input = std.sys.Stdio.read_all_bytes(2000000)?.to_str()?
    for line in input.lines() {
        if line.len() > 0 {
            let fields = line.split(" ")
            let xs: Vec<u64> = []
            for i in 1..fields.len() {
                xs.push(std.num.parse_u64(fields[i])?)
            }
            let answer = solve(xs)
            std.sys.Stdio.write_out("$answer\\n")?
        }
    }
}
""",
    ),
}


def extract(text):
    """Allow a single complete fenced block or bare source. No syntax repair."""
    text = text.strip()
    if "```" in text:
        blocks = re.findall(r"```[^\n`]*\n(.*?)```", text, re.DOTALL)
        if len(blocks) != 1 or text.count("```") != 2:
            return None
        text = blocks[0].strip()
    if not text or "\0" in text or len(text.encode()) > MAX_BYTES:
        return None
    return text


def image_id():
    return sp.check_output(
        ["docker", "image", "inspect", "--format", "{{.Id}}", IMAGE],
        text=True,
        timeout=10,
    ).strip()


def sandbox(image, lang, source, cases):
    require(
        re.fullmatch("sha256:[0-9a-f]{64}", image), "use the immutable local image id"
    )
    name = "e44-" + uuid.uuid4().hex
    cmd = [
        "docker",
        "run",
        "-i",
        "--rm",
        "--pull=never",
        "--name",
        name,
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=64",
        "--memory=1536m",
        "--memory-swap=1536m",
        "--cpus=1",
        "--user=65534:65534",
        "--tmpfs=/work:rw,exec,nosuid,nodev,size=160m,mode=1777",
        "--tmpfs=/tmp:rw,exec,nosuid,nodev,size=384m,mode=1777",
        "--ulimit",
        "nofile=256:256",
        "--log-driver=none",
        image,
        "python3",
        "-IB",
        "-c",
        (JUDGE / "inside.py").read_text(),
    ]
    prefix, suffix = WRAP[lang]
    payload = json.dumps(
        {
            "language": lang,
            "source": prefix + source + "\n" + suffix,
            "stdin": "".join(" ".join(map(str, [len(xs), *xs])) + "\n" for xs in cases),
        }
    ).encode()
    try:
        p = sp.run(cmd, input=payload, capture_output=True, timeout=45, check=False)
    except sp.TimeoutExpired:
        sp.run(
            ["docker", "rm", "-f", name], timeout=10, capture_output=True, check=False
        )
        raise
    if p.returncode:
        raise RuntimeError(f"judge exited {p.returncode}: {p.stderr[:500]!r}")
    require(len(p.stdout) < 500000, "unexpected judge response")
    return json.loads(p.stdout)


def grade(task, result, cases):
    """Only public mismatches or build errors enter the next model prompt."""
    if result["stage"] == "build":
        return "compile", "Build failed: " + str(result.get("diagnostic", ""))[:1200]
    if result["stage"] == "run":
        return (
            "execution",
            "The program failed at runtime or exceeded the time/output budget.",
        )
    require(
        result["stage"] == "output" and result["status"] == 0, "invalid judge stage"
    )
    lines = result["output"].splitlines()
    for i, xs in enumerate(cases):
        expected = str(oracle(task, xs))
        if i >= len(lines) or lines[i] != expected:
            if i < len(PUBLIC[task]):
                return (
                    "public",
                    f"Public test {xs} expected {expected}. Check your function and return type.",
                )
            return "hidden", "An additional correctness test failed."
    if len(lines) != len(cases):
        return "output", "The program produced extra output."
    return "pass", "All tests passed."


def evaluate(image, lang, task, text):
    source = extract(text)
    if source is None:
        return {
            "verdict": "format",
            "feedback": "Provide exactly one complete function.",
            "build_ns": 0,
            "run_ns": 0,
            "sandbox_ns": 0,
        }
    cases = suite(task)
    start = now()
    result = sandbox(image, lang, source, cases)
    elapsed = now() - start
    verdict, feedback = grade(task, result, cases)
    return {**result, "verdict": verdict, "feedback": feedback, "sandbox_ns": elapsed}
