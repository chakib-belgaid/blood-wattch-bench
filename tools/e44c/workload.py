"""Inputs and immutable pairings shared by capture and offline replay."""

import hashlib
import json
import random

import runtime
from tasks import TASKS, prompt

from tools.e44b import source

from .deployment import ROSTER

LANGUAGES = ("blood", "rattle", "rust", "cpp", "python", "js")
SEEDS = tuple(runtime.PARAM["seeds"])
RATTLE_SIGNATURE = "fn solve(xs: &[u64]) -> u64"
RATTLE_CARD = """Rattle (Anthropic), plain .rt files. Compile with --unproved. No contracts, proofs or dialect attribute. Index with usize. Use mut for mutable values, min and max as methods. Example:
fn sum(xs: &[u64]) -> u64 {
    let mut a: Vec<u64> = Vec::new();
    for i in 0..xs.len() { a.push(xs[i]); }
    let mut total = 0u64;
    for v in a { total += v; }
    total
}"""


def question(task, lang):
    if lang != "rattle":
        return prompt(task, lang)
    # Keep the pilot task, examples, budget and prompt structure byte-identical.
    from tasks import CARDS

    signature, example = CARDS["rust"]
    base = prompt(task, "rust")
    assert signature == RATTLE_SIGNATURE and example in base
    return base.replace("function in Rust.", "function in Rattle.", 1).replace(
        example, RATTLE_CARD
    )


def extract(text):
    # The only new Markdown tags. A split "fn" is source, never a tag.
    if text.count(source.FENCE) == 2:
        prefix, block, suffix = text.split(source.FENCE)
        tag, newline, rest = block.partition("\n")
        if newline and tag.strip().lower() in {"rt", "rattle"}:
            text = prefix + source.FENCE + "\n" + rest + source.FENCE + suffix
    return source.extract(text)


def hashed(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


def order(seed, *, agent):
    """Same order for each deployment within a seed, with a rotating first language."""
    tasks = list(TASKS if agent else runtime.CASES)
    random.Random(seed).shuffle(tasks)
    shift = SEEDS.index(seed)
    for task in tasks:
        languages = [
            lang
            for lang in LANGUAGES
            if lang != "python" or not task.startswith("long-")
        ]
        random.Random(("E44c-agent-" if agent else "E44c-worker-") + task).shuffle(
            languages
        )
        for lang in languages[shift:] + languages[:shift]:
            yield task, lang


def worker_plan():
    return [(s, task, lang) for s in SEEDS for task, lang in order(s, agent=False)]


def groups():
    # Keep both Inkling deployments adjacent without always going first.
    for seed, keys in zip(SEEDS, ROSTER["blocks"], strict=True):
        if sorted(keys) != sorted(ROSTER["order"]):
            raise ValueError("unbalanced roster")
        for key in keys:
            yield seed, key


def agent_plan():
    return [
        (s, model, task, lang)
        for s, model in groups()
        for task, lang in order(s, agent=True)
    ]
