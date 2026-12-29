"""Unscored model, host and MCP controls. No model sees any benchmark problem."""

import argparse
import time
from pathlib import Path

from audit import Trace, load, require
from meter import meter, now, write

from . import PREFLIGHT, ROOT, plan
from . import deployment as llm
from .run import warm


def probe(key):
    return llm.request(
        key,
        [
            {"role": "user", "content": "Reply with the word FIRST."},
            {"role": "assistant", "content": "FIRST"},
            {"role": "user", "content": "Now reply with exactly the word SECOND."},
        ],
        102,
    )


def validate(models, target):
    require(set(models) == set(llm.ORDER), "deployment controls missing")
    for key, control in models.items():
        require(control["server"] == plan.server(key, target), "wrong deployment")
        llm.validate_warm(key, control["warm"])
        require(control["request"] == probe(key), "wrong probe")
        reply = control["reply"]
        llm.check_reply(key, reply)
        answer = reply["choices"][0]["message"].get("content") or ""
        require(answer.strip().strip(".") == "SECOND", "multi-turn control")


def exercise_meter(root):
    root.mkdir()
    with meter(root) as m, m.capture("check", {"stage": "unscored"}):
        a = now()
        time.sleep(2)
        b = now()
    write(root / "window.json", [a, b])
    trace = Trace(root)
    nums = trace.verify("check", {"stage": "unscored"})
    require(
        trace.times[nums[0] - 1] <= a < b <= trace.times[nums[-1] - 1],
        "meter control coverage",
    )
    return load(root / "meter.json")


def exercise_models(root, weights, target):
    result = {}
    for key in llm.ORDER:
        plan.prior.idle()
        plan.prior.power()
        folder = root / key
        folder.mkdir()
        path = llm.weights(key, weights)
        with llm.serve(key, path, folder / "server.log") as endpoint:
            warm(key, endpoint, folder, target)
            body = probe(key)
            result[key] = {
                "server": load(folder / "server.json"),
                "warm": load(folder / "warm.json"),
                "request": body,
                "reply": llm.generate(endpoint, key, body),
            }
        print(key, "warm and multi-turn completed", flush=True)
    validate(result, target)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--weights", type=Path, default=ROOT / "out/e44b/weights")
    parser.add_argument("--meter-only", action="store_true")
    args = parser.parse_args()
    args.out.mkdir()
    identity = plan.client()
    write(args.out / "client.json", identity)
    m = exercise_meter(args.out / "meter")
    require(m == load(plan.prior.RECEIPT.with_name("meter.json")), "meter drift")
    write(args.out / "meter.json", m)
    print("MCP control passed", flush=True)
    if not args.meter_only:
        target = load(PREFLIGHT / "target.json")["target"]
        plan.require_controls(load(PREFLIGHT / "controls.json"), target)
        models = exercise_models(args.out, args.weights, target)
        write(args.out / "model-controls.json", models)
        require(plan.client() == identity, "host changed")


if __name__ == "__main__":
    main()
