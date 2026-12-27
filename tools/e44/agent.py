"""One local model, one bounded repair loop, one Wattch MCP window per task."""

import argparse
import hashlib
import http.client
import json
import os
import random
import secrets
import socket
import subprocess as sp
import time
import tomllib
from contextlib import contextmanager
from pathlib import Path

from audit import require
from grader import evaluate, image_id
from meter import NS, digest, meter, now, write
from protocol import check_hold, fingerprint
from runtime import HERE, LANGS, PARAM
from tasks import TASKS, prompt

CFG = tomllib.loads((HERE / "agent.toml").read_text())
MODEL = CFG["model"]


def weights(directory):
    paths = [directory / f"{MODEL}-{i:05d}-of-00002.gguf" for i in (1, 2)]
    for path, sha in zip(paths, CFG["sha256"], strict=True):
        require(digest(path) == sha, "weight mismatch")
    return paths[0].resolve()


def plan():
    for index, seed in enumerate(PARAM["seeds"]):
        tasks = list(TASKS)
        random.Random(seed).shuffle(tasks)
        for task in tasks:
            langs = LANGS.copy()
            random.Random("E44-agent-" + task).shuffle(langs)
            for lang in langs[index:] + langs[:index]:
                yield seed, task, lang


def http_json(endpoint, path, request=None, timeout=5):
    port, token = endpoint
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        conn.request(
            "GET" if request is None else "POST",
            path,
            None if request is None else json.dumps(request).encode(),
            {"Content-Type": "application/json", "Authorization": "Bearer " + token},
        )
        response = conn.getresponse()
        raw = response.read(4 * 1024**2)
        if response.status != 200:
            raise RuntimeError(f"server {response.status}: {raw[:500]!r}")
        return json.loads(raw)
    finally:
        conn.close()


@contextmanager
def serve(path, log):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    command = [
        "llama-server",
        "-m",
        str(path),
        "--alias",
        MODEL,
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "-np",
        "1",
        "-c",
        str(CFG["context"]),
        "-ngl",
        "all",
        "--fit",
        "off",
        "--jinja",
        "--reasoning",
        "off",
        "--no-webui",
        "--cors-origins",
        "localhost",
        "--no-cache-prompt",
        "--cache-ram",
        "0",
    ]
    token = secrets.token_hex(32)
    endpoint = (port, token)
    with log.open("xb") as f:
        proc = sp.Popen(
            command,
            stdout=f,
            stderr=sp.STDOUT,
            stdin=sp.DEVNULL,
            env={**os.environ, "LLAMA_API_KEY": token},
        )
        try:
            until = now() + 300 * NS
            while now() < until:
                require(
                    proc.poll() is None, "local model failed to load, see server log"
                )
                try:
                    if http_json(endpoint, "/health")["status"] == "ok":
                        break
                except (OSError, RuntimeError, http.client.HTTPException):
                    pass
                time.sleep(0.5)
            else:
                raise TimeoutError("local model did not start")
            props = http_json(endpoint, "/props")
            require(
                props["total_slots"] == 1
                and props["default_generation_settings"]["n_ctx"] == CFG["context"],
                "unexpected serving configuration",
            )
            info = {
                "build": props["build_info"],
                "slots": props["total_slots"],
                "ctx": props["default_generation_settings"]["n_ctx"],
                "command": [
                    path.name
                    if v == str(path)
                    else "<loopback-port>"
                    if v == str(port)
                    else v
                    for v in command
                ],
                "weights": CFG["sha256"],
                "revision": CFG["revision"],
            }
            yield endpoint, info
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=20)
            except sp.TimeoutExpired:
                proc.kill()
                proc.wait()


def request(messages, seed):
    return {
        "model": MODEL,
        **CFG["sampling"],
        "messages": list(messages),
        "seed": seed,
        "chat_template_kwargs": {"enable_thinking": False, "reasoning_effort": "off"},
    }


def generate(endpoint, body):
    reply = http_json(endpoint, "/v1/chat/completions", body, CFG["request_timeout_s"])
    check_reply(reply)
    return reply


def check_reply(reply):
    require(reply["model"] == MODEL and len(reply["choices"]) == 1, "wrong deployment")
    choice = reply["choices"][0]
    require(
        choice["finish_reason"] in ("stop", "length")
        and not choice["message"].get("reasoning_content")
        and isinstance(choice["message"]["content"], str),
        "unexpected answer mode",
    )
    use = reply["usage"]
    require(
        use["prompt_tokens"] > 0
        and 0 < use["completion_tokens"] <= CFG["sampling"]["max_tokens"]
        and use["total_tokens"]
        == use["prompt_tokens"] + use["completion_tokens"]
        <= CFG["context"],
        "token accounting",
    )
    require(
        reply["timings"]["cache_n"] == 0
        and reply["timings"]["prompt_n"] == use["prompt_tokens"]
        and reply["timings"]["predicted_n"] == use["completion_tokens"],
        "prompt reuse or timing mismatch",
    )


def warm(endpoint):
    for seed in (100, 101):
        body = request(
            [{"role": "user", "content": "Reply with exactly the word READY."}], seed
        )
        reply = generate(endpoint, body)
        require(
            reply["choices"][0]["message"]["content"].strip().strip(".") == "READY",
            "serving rehearsal",
        )
        yield reply


def fix_message(feedback):
    return {
        "role": "user",
        "content": feedback
        + "\nTry again. Return only the complete corrected function, using the original signature.",
    }


def episode(endpoint, image, seed, task, lang):
    messages = [{"role": "user", "content": prompt(task, lang)}]
    attempts = []
    start = now()
    for i in range(CFG["attempts"]):
        body = request(messages, seed + i * 10000)
        issued = now()
        try:
            reply = generate(endpoint, body)
        except TimeoutError:
            attempts.append(
                {
                    "request": body,
                    "issued": issued,
                    "received": now(),
                    "end": now(),
                    "judge": {"verdict": "generation_timeout"},
                }
            )
            break
        received = now()
        choice = reply["choices"][0]
        code = choice["message"]["content"]
        if choice["finish_reason"] == "length":
            result = {
                "verdict": "length",
                "feedback": "The answer hit the token limit. Make it shorter.",
                "build_ns": 0,
                "run_ns": 0,
                "sandbox_ns": 0,
            }
        else:
            result = evaluate(image, lang, task, code)
        end = now()
        attempts.append(
            {
                "request": body,
                "reply": reply,
                "issued": issued,
                "received": received,
                "end": end,
                "judge": result,
            }
        )
        if result["verdict"] == "pass" or end - start >= CFG["trial_timeout_s"] * NS:
            break
        messages.extend(
            [{"role": "assistant", "content": code}, fix_message(result["feedback"])]
        )
    return {"start": start, "end": attempts[-1]["end"], "attempts": attempts}


def labels(seed, task, lang):
    return {
        "seed": str(seed),
        "language": lang,
        "task": task,
        "model": MODEL,
        "prompt_sha256": hashlib.sha256(prompt(task, lang).encode()).hexdigest(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("weights", type=Path)
    parser.add_argument("--preflight", action="store_true")
    args = parser.parse_args()
    check_hold()
    root = args.out.resolve()
    root.mkdir()
    write(root / "method.json", {"sha256": fingerprint()})
    image = image_id()
    path = weights(args.weights)
    with serve(path, root / "server.log") as (endpoint, info):
        info["image"] = image
        write(root / "server.json", info)
        write(root / "warm.json", list(warm(endpoint)))
        print("Serving checks passed.", info, flush=True)
        if args.preflight:
            return
        (root / "cells").mkdir()
        write(root / "schedule.json", list(plan()))
        with meter(root) as m:
            for seed, task, lang in plan():
                name = f"{seed}-{task}-{lang}"
                tags = labels(seed, task, lang)
                time.sleep(2)
                with m.capture(name, tags):
                    trial = episode(endpoint, image, seed, task, lang)
                write(root / "cells" / (name + ".json"), {"labels": tags, **trial})
                print(
                    name,
                    [a["judge"]["verdict"] for a in trial["attempts"]],
                    round((trial["end"] - trial["start"]) / NS, 2),
                    flush=True,
                )


if __name__ == "__main__":
    main()
