"""One live episode and deterministic replay of its request, code and verdict history."""

from collections import Counter

import agent
from audit import require
from grader import grade
from meter import NS, now
from tasks import prompt, suite

from . import source
from .deployment import CFG, MODELS, check_reply, generate, request


def labels(key, seed, task, lang):
    return {
        **agent.labels(seed, task, lang),
        "model": MODELS[key]["name"],
        "protocol": "exp44b",
    }


def initial(task, lang):
    return [{"role": "user", "content": prompt(task, lang)}]


def content(choice):
    # Never compile hidden reasoning or include it in the next user message.
    return choice["message"].get("content") or ""


def not_submitted(choice):
    if choice["finish_reason"] == "length":
        return source.skipped(
            "length", "The answer hit the token limit. Make it shorter."
        )
    if choice["message"].get("refusal"):
        return source.skipped("refusal", "Provide exactly one complete function.")
    return None


def feedback(choice, result):
    return [
        {"role": "assistant", "content": content(choice)},
        agent.fix_message(result["feedback"]),
    ]


def episode(endpoint, image, key, seed, task, lang):
    messages = initial(task, lang)
    attempts = []
    start = now()
    for i in range(CFG["attempts"]):
        body = request(key, messages, seed + i * 10000)
        attempt = {"request": body, "issued": now()}
        attempts.append(attempt)
        try:
            reply = generate(endpoint, key, body)
        except TimeoutError:
            attempt.update(
                received=now(), end=now(), judge={"verdict": "generation_timeout"}
            )
            break
        attempt.update(received=now(), reply=reply)
        choice = reply["choices"][0]
        result = not_submitted(choice) or source.evaluate(
            image, lang, task, content(choice)
        )
        attempt.update(end=now(), judge=result)
        if (
            result["verdict"] == "pass"
            or attempt["end"] - start >= CFG["trial_timeout_s"] * NS
        ):
            break
        messages.extend(feedback(choice, result))
    return {"start": start, "end": attempts[-1]["end"], "attempts": attempts}


def verify_judge(task, choice, result, elapsed):
    skipped = not_submitted(choice)
    if not skipped:
        extracted = source.extract(content(choice))
        if extracted is None:
            skipped = source.skipped("format", "Provide exactly one complete function.")
        else:
            require(result["source"] == extracted, "different source submitted")
    if skipped:
        require(skipped == result, "invalid rejection")
        return
    require(
        min(result["build_ns"], result["run_ns"]) >= 0
        and result["build_ns"] + result["run_ns"] <= result["sandbox_ns"] <= elapsed,
        "invalid stage duration",
    )
    require(
        grade(task, result, suite(task)) == (result["verdict"], result["feedback"]),
        "verdict or feedback changed",
    )


def replay(cell, key, seed, task, lang):
    attempts = cell["attempts"]
    start = last = cell["start"]
    require(cell["labels"] == labels(key, seed, task, lang), "trial labels")
    require(
        0 < len(attempts) <= CFG["attempts"] and attempts[-1]["end"] == cell["end"],
        "attempt budget or end",
    )
    messages = initial(task, lang)
    outcomes = []
    totals = Counter()
    end_budget = start + CFG["trial_timeout_s"] * NS
    for i, a in enumerate(attempts):
        require(
            last < end_budget and last <= a["issued"] < a["received"] <= a["end"],
            "agent clock",
        )
        require(
            a["request"] == request(key, messages, seed + i * 10000), "request drift"
        )
        last = a["end"]
        totals["generation_ns"] += a["received"] - a["issued"]
        result = a["judge"]
        verdict = result["verdict"]
        outcomes.append(verdict)
        if verdict == "generation_timeout":
            require(
                i == len(attempts) - 1
                and "reply" not in a
                and result == {"verdict": verdict},
                "timeout handling",
            )
            break
        check_reply(key, a["reply"])
        choice = a["reply"]["choices"][0]
        verify_judge(task, choice, result, last - a["received"])
        for k in ("prompt_tokens", "completion_tokens"):
            totals[k] += a["reply"]["usage"][k]
        for k in ("build_ns", "run_ns", "sandbox_ns"):
            totals[k] += result[k]
        if verdict == "pass":
            require(i == len(attempts) - 1, "attempt after pass")
        messages.extend(feedback(choice, result))
    timed_out = outcomes[-1] == "generation_timeout"
    solved = outcomes[-1] == "pass" and last <= end_budget
    require(
        solved or timed_out or last >= end_budget or len(attempts) == CFG["attempts"],
        "premature stop",
    )
    elapsed = (last - start) / NS
    return {
        "passed": solved,
        "first_pass": solved and len(attempts) == 1,
        "attempts": len(attempts),
        "outcomes": "/".join(outcomes),
        "spent_s": elapsed,
        "response_s": (attempts[-1]["received"] - start) / NS if solved else None,
        "pass_s": elapsed if solved else None,
        **{
            k + "_s": totals[k + "_ns"] / NS
            for k in ("generation", "build", "run", "sandbox")
        },
        **{
            k: totals[k] if not timed_out else None
            for k in ("prompt_tokens", "completion_tokens")
        },
    }
