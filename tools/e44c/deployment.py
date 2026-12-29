"""One llama.cpp release for the four local deployments, including Thinkingless."""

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
from meter import NS, digest, now

from tools.e44b import deployment as frozen

from . import HERE, ROOT

ROSTER = tomllib.loads((HERE / "roster.toml").read_text())
ENGINE = ROSTER["engine"]
ADAPTER = ROSTER["thinkingless"]
ORDER = ROSTER["order"]
MODELS = {
    **frozen.MODELS,
    "thinkingless": {
        **frozen.MODELS[ADAPTER["base"]],
        "name": ADAPTER["name"],
        "adapter": ADAPTER,
    },
}
SPEC = {
    "models": MODELS,
    "build": ENGINE["build"],
    "binaries": {**frozen.SPEC["binaries"], "llama-server": ENGINE["server_sha256"]},
    "params": {**frozen.SPEC["params"], "model_order": ORDER},
}
ADAPTER_FILE = ROOT / "out/e44c/think" / Path(ADAPTER["file"]).name


def base(key):
    return ADAPTER["base"] if key == "thinkingless" else key


def weights(key, folder):
    if key == "thinkingless":
        require(
            digest(ADAPTER_FILE) == ADAPTER["sha256"], "different Thinkingless LoRA"
        )
    return frozen.weights(base(key), folder)


def request(key, messages, seed):
    body = frozen.request(base(key), messages, seed)
    return {**body, "model": MODELS[key]["name"]}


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


def command(key, path, port, adapter=None):
    cmd = frozen.command(base(key), path, port)
    cmd[cmd.index("--alias") + 1] = MODELS[key]["name"]
    if key == "thinkingless":
        cmd.extend(["--lora", str(adapter or ADAPTER_FILE)])
    return cmd


def expected_adapters(key):
    if key != "thinkingless":
        return []
    return [
        {
            "id": 0,
            "file": ADAPTER_FILE.name,
            "sha256": ADAPTER["sha256"],
            "scale": ADAPTER["scale"],
        }
    ]


def adapters(key, endpoint):
    live = http_json(endpoint, "/lora-adapters")
    require(
        isinstance(live, list) and len(live) == int(key == "thinkingless"),
        "unexpected live adapter count",
    )
    result = []
    for item in live:
        p = Path(item["path"])
        require(p.resolve() == ADAPTER_FILE.resolve(), "wrong live adapter")
        result.append(
            {
                "id": item["id"],
                "file": p.name,
                "sha256": digest(p),
                "scale": item["scale"],
            }
        )
    require(result == expected_adapters(key), "adapter identity or scale changed")
    return result


def identity(key):
    model = MODELS[key]
    return {
        "model": model,
        "engine": ENGINE,
        "build": SPEC["build"],
        "ctx": CFG["context"],
        "slots": 1,
        "adapters": expected_adapters(key),
        "command": command(
            key, Path(model["files"][0]).name, "<loopback-port>", ADAPTER_FILE.name
        ),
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
