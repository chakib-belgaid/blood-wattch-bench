"""Monotonic client wait, deterministic request audit, and independent retest."""

import hashlib
from collections import Counter

from audit import require
from grader import grade
from meter import NS, now, write
from tasks import suite

from tools.e44b import source
from tools.e44b import trial as previous
from tools.e44b.replay import challenge

from . import deployment as llm
from . import judge
from .workload import extract, hashed, question


def labels(key, seed, task, lang):
    return {
        "protocol": "exp44c",
        "model": llm.MODELS[key]["name"],
        "language": lang,
        "task": task,
        "seed": str(seed),
        "prompt_sha256": hashlib.sha256(question(task, lang).encode()).hexdigest(),
    }


def episode(endpoint, target, key, seed, task, lang, failed=None):
    """Send only the final text to the judge. Log partial history on infrastructure loss."""
    messages = [{"role": "user", "content": question(task, lang)}]
    attempts = []
    tags = labels(key, seed, task, lang)
    start = now()
    try:
        for i in range(llm.CFG["attempts"]):
            body = llm.request(key, messages, seed + i * 10000)
            a = {"request": body, "issued": now()}
            attempts.append(a)
            try:
                reply = llm.generate(endpoint, key, body)
            except TimeoutError:
                a.update(
                    received=now(), end=now(), judge={"verdict": "generation_timeout"}
                )
                break
            a.update(received=now(), reply=reply)
            choice = reply["choices"][0]
            result = previous.not_submitted(choice) or judge.evaluate(
                target, lang, task, previous.content(choice)
            )
            a.update(end=now(), judge=result)
            if (
                result["verdict"] == "pass"
                or a["end"] - start >= llm.CFG["trial_timeout_s"] * NS
            ):
                break
            messages.extend(previous.feedback(choice, result))
    except BaseException as exc:
        if failed is not None:
            write(
                failed,
                {
                    "labels": tags,
                    "start": start,
                    "end": now(),
                    "attempts": attempts,
                    "fault": type(exc).__name__,
                },
            )
        raise
    return {
        "labels": tags,
        "start": start,
        "end": attempts[-1]["end"],
        "attempts": attempts,
    }


def verify_judge(target, task, lang, choice, result, elapsed):
    skipped = previous.not_submitted(choice)
    if not skipped:
        submitted = extract(previous.content(choice))
        if submitted is None:
            skipped = source.skipped("format", "Provide exactly one complete function.")
    if skipped:
        require(skipped == result, "changed rejection")
        return
    cases = suite(task)
    require(
        submitted == result["source"]
        and result["submitted_sha256"] == hashed(judge.payload(lang, submitted, cases)),
        "changed extracted or wrapped function",
    )
    require(
        result["target"] == target and result["isolation"] == judge.ISOLATION,
        "different judge",
    )
    require(
        min(result["build_ns"], result["run_ns"]) >= 0
        and result["build_ns"] + result["run_ns"] <= result["sandbox_ns"] <= elapsed,
        "invalid stage duration",
    )
    require(
        grade(task, result, cases) == (result["verdict"], result["feedback"]),
        "wrong feedback or verdict",
    )


def replay(cell, target, key, seed, task, lang):
    attempts = cell["attempts"]
    start = last = cell["start"]
    require(cell["labels"] == labels(key, seed, task, lang), "trial labels")
    require(
        0 < len(attempts) <= llm.CFG["attempts"] and attempts[-1]["end"] == cell["end"],
        "budget or endpoint",
    )
    messages = [{"role": "user", "content": question(task, lang)}]
    outcomes = []
    totals = Counter()
    deadline = start + llm.CFG["trial_timeout_s"] * NS
    for i, a in enumerate(attempts):
        require(
            last < deadline and last <= a["issued"] < a["received"] <= a["end"],
            "invalid client clock",
        )
        require(
            a["request"] == llm.request(key, messages, seed + i * 10000),
            "prompt or sampling drift",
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
                "timeout history",
            )
            break
        llm.check_reply(key, a["reply"])
        choice = a["reply"]["choices"][0]
        if choice["finish_reason"] == "length" and not previous.content(choice).strip():
            totals["empty_at_limit"] += 1
        verify_judge(target, task, lang, choice, result, last - a["received"])
        for k in ("prompt_tokens", "completion_tokens"):
            totals[k] += a["reply"]["usage"][k]
        for k in ("build_ns", "run_ns", "sandbox_ns"):
            totals[k] += result[k]
        if verdict == "pass":
            require(i == len(attempts) - 1, "unexpected retry")
        messages.extend(previous.feedback(choice, result))
    timeout = outcomes[-1] == "generation_timeout"
    solved = outcomes[-1] == "pass" and last <= deadline
    require(
        solved or timeout or last >= deadline or len(attempts) == llm.CFG["attempts"],
        "early termination",
    )
    spent = (last - start) / NS
    return {
        "passed": solved,
        "first_pass": solved and len(attempts) == 1,
        "attempts": len(attempts),
        "outcomes": "/".join(outcomes),
        "empty_at_limit": totals["empty_at_limit"],
        "spent_s": spent,
        "response_s": (attempts[-1]["received"] - start) / NS if solved else None,
        "pass_s": spent if solved else None,
        **{
            k + "_s": totals[k + "_ns"] / NS
            for k in ("generation", "build", "run", "sandbox")
        },
        **{
            k: totals[k] if not timeout else None
            for k in ("prompt_tokens", "completion_tokens")
        },
    }


def independent(target, source, lang, task, record, *, execute=False):
    """Expected results from a second algorithm stay out of the sandbox."""
    cases = challenge.challenge(task)
    data = judge.payload(lang, source, cases)
    binding = {"target": target, "payload_sha256": hashed(data), "count": len(cases)}
    if execute and not record.exists():
        write(record, {**binding, "result": judge.invoke(target, data)})
    from audit import load

    evidence = load(record)
    result = evidence.pop("result")
    require(
        evidence == binding and result["isolation"] == judge.ISOLATION,
        "challenge identity changed",
    )
    return (
        result["stage"] == "output"
        and result["status"] == 0
        and result["output"].splitlines()
        == [str(challenge.alternate(task, x)) for x in cases]
    )
