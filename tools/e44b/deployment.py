"""Pin and exercise the three local, single-slot GGUF deployments."""

import argparse
import http.client
import os
import secrets
import socket
import subprocess as sp
import time
import tomllib
from contextlib import contextmanager
from pathlib import Path

from agent import CFG, http_json
from audit import require
from meter import NS, digest, now, write
from setup_mac import download

from . import HERE, ROOT

SPEC = tomllib.loads((HERE / "experiment.toml").read_text())
MODELS = SPEC["models"]
ORDER = SPEC["params"]["model_order"]


def weights(key, folder, fetch=False):
    model = MODELS[key]
    paths = []
    for name, sha in zip(model["files"], model["sha256"], strict=True):
        dest = folder / Path(name).name
        if key == "qwen4" and not dest.exists():
            pilot = ROOT / "out/e44/weights" / dest.name
            if pilot.is_file():
                dest = pilot
        if fetch:
            url = f"https://huggingface.co/{model['repo']}/resolve/{model['revision']}/{name}"
            download(url, dest, sha)
        else:
            require(digest(dest) == sha, f"weight mismatch {dest.name}")
        paths.append(dest.resolve())
    require(len({p.parent for p in paths}) == 1, "split weights in different folders")
    return paths[0]


def request(key, messages, seed):
    return {
        "model": MODELS[key]["name"],
        **CFG["sampling"],
        "messages": list(messages),
        "seed": seed,
        "chat_template_kwargs": MODELS[key]["template"],
    }


def check_reply(key, reply):
    require(
        reply["model"] == MODELS[key]["name"]
        and reply["system_fingerprint"] == SPEC["build"]
        and len(reply["choices"]) == 1,
        "wrong deployment",
    )
    choice = reply["choices"][0]
    message = choice["message"]
    require(
        choice["finish_reason"] in ("stop", "length")
        and message["role"] == "assistant"
        and not message.get("tool_calls")
        and all(
            isinstance(message.get(k), (str, type(None)))
            for k in ("content", "reasoning_content", "refusal")
        )
        and any(k in message for k in ("content", "reasoning_content", "refusal")),
        "unexpected answer mode",
    )
    if MODELS[key]["reasoning"] == "off":
        require(not message.get("reasoning_content"), "reasoning unexpectedly enabled")
    use = reply["usage"]
    times = reply["timings"]
    require(
        use["prompt_tokens"] > 0
        and 0 < use["completion_tokens"] <= CFG["sampling"]["max_tokens"]
        and use["total_tokens"]
        == use["prompt_tokens"] + use["completion_tokens"]
        <= CFG["context"],
        "token accounting",
    )
    require(
        times["cache_n"]
        == use.get("prompt_tokens_details", {}).get("cached_tokens", 0)
        == 0
        and times["prompt_n"] == use["prompt_tokens"]
        and times["predicted_n"] == use["completion_tokens"],
        "prompt reuse or timing mismatch",
    )


def generate(endpoint, key, body):
    reply = http_json(endpoint, "/v1/chat/completions", body, CFG["request_timeout_s"])
    check_reply(key, reply)
    return reply


def command(key, path, port):
    return [
        "llama-server",
        "-m",
        str(path),
        "--alias",
        MODELS[key]["name"],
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
        MODELS[key]["reasoning"],
        "--reasoning-format",
        "deepseek",
        "--no-webui",
        "--cors-origins",
        "localhost",
        "--no-cache-prompt",
        "--cache-ram",
        "0",
    ]


def identity(key):
    model = MODELS[key]
    return {
        "model": model,
        "image": SPEC["image"],
        "build": SPEC["build"],
        "ctx": CFG["context"],
        "slots": 1,
        "command": command(key, Path(model["files"][0]).name, "<loopback-port>"),
    }


@contextmanager
def serve(key, path, log):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    token = secrets.token_hex(32)
    endpoint = (port, token)
    with log.open("xb") as f:
        proc = sp.Popen(
            command(key, path, port),
            stdout=f,
            stderr=sp.STDOUT,
            stdin=sp.DEVNULL,
            env={**os.environ, "LLAMA_API_KEY": token},
        )
        try:
            until = now() + 300 * NS
            while now() < until:
                require(proc.poll() is None, f"local model failed to load, see {log}")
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
                and props["default_generation_settings"]["n_ctx"] == CFG["context"]
                and props["build_info"] == SPEC["build"],
                "unexpected serving configuration",
            )
            yield endpoint
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=20)
            except sp.TimeoutExpired:
                proc.kill()
                proc.wait()


def warm_request(key, seed):
    return request(
        key, [{"role": "user", "content": "Reply with exactly the word READY."}], seed
    )


def validate_warm(key, records):
    require(len(records) == 2, "wrong warmup count")
    for seed, row in zip((100, 101), records, strict=True):
        require(row["request"] == warm_request(key, seed), "wrong warmup")
        reply = row["reply"]
        check_reply(key, reply)
        choice = reply["choices"][0]
        require(
            choice["finish_reason"] == "stop"
            and (choice["message"].get("content") or "").strip().strip(".") == "READY",
            "model warmup did not return READY",
        )


def warm(key, endpoint, root):
    write(root / "server.json", identity(key))
    rows = []
    for seed in (100, 101):
        body = warm_request(key, seed)
        rows.append({"request": body, "reply": generate(endpoint, key, body)})
    write(root / "warm.json", rows)
    validate_warm(key, rows)
    print(
        key,
        "serving controls passed",
        [r["reply"]["usage"]["completion_tokens"] for r in rows],
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--weights", type=Path, default=ROOT / "out/e44b/weights")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--models", nargs="+", choices=ORDER, default=ORDER)
    args = parser.parse_args()
    args.out.mkdir()
    for key in args.models:
        root = args.out / key
        root.mkdir()
        path = weights(key, args.weights, args.fetch)
        print(key, "weights verified", flush=True)
        with serve(key, path, root / "server.log") as endpoint:
            warm(key, endpoint, root)
            # Exercise multi-turn rendering without any scored prompt.
            body = request(
                key,
                [
                    {"role": "user", "content": "Reply with the word FIRST."},
                    {"role": "assistant", "content": "FIRST"},
                    {
                        "role": "user",
                        "content": "Now reply with exactly the word SECOND.",
                    },
                ],
                102,
            )
            reply = generate(endpoint, key, body)
            write(root / "control.json", {"request": body, "reply": reply})
            require(
                (reply["choices"][0]["message"].get("content") or "").strip().strip(".")
                == "SECOND",
                "multi-turn control",
            )
            print(key, "multi-turn control passed", flush=True)


if __name__ == "__main__":
    main()
