"""Fixed problem descriptions and a held-out functional judge. Integer arithmetic only."""

import heapq
import random

TASKS = {
    "backlog": """A buffer starts empty. xs contains consecutive pairs [arrivals, capacity] for successive ticks. Add arrivals, then serve as many waiting jobs as possible up to capacity. At the end of each tick keep at most 17 waiting jobs, dropping excess. Return the sum of the END-of-tick queue sizes. Each input number is in 0..50 inclusive.""",
    "union": """xs contains consecutive [start, end] pairs of half-open intervals [start,end), in arbitrary order. Count the number of distinct integer ticks covered by at least one interval. Duplicates, touching, nested and empty intervals are legal. Each pair obeys 0 <= start <= end <= 200. Do not double-count overlaps.""",
    "retry": """xs contains consecutive pairs [release_tick, failures] in original job order. Each job is initially ready at its release_tick. One server starts at tick 0. Whenever free, run the ready job with the smallest (ready_tick, original_zero_based_job_index) lexicographically. If none are ready, jump to the earliest ready_tick. An attempt starting at t finishes at t+1. A job fails its first 'failures' attempts. After the kth failure (k starts at 1 for that job) it becomes ready again at finish_tick + 2^(k-1). Reinsert it immediately with this new ready_tick. A success removes the job. Return the sum of (original_zero_based_job_index + 1) * successful_finish_tick. Release ticks range from 0 to 20 inclusive, failures from 0 to 4 inclusive. Input can be unsorted.""",
}
PUBLIC = {
    "backlog": [[], [3, 1], [25, 10, 0, 4], [32, 2, 1, 1, 0, 50]],
    "union": [[], [2, 5], [5, 7, 0, 3, 2, 6], [4, 4, 0, 2, 0, 2, 2, 4]],
    "retry": [[], [0, 0], [0, 1, 0, 0], [3, 0, 0, 2, 2, 1]],
}


def oracle(task, xs):
    pairs = list(zip(xs[::2], xs[1::2], strict=True))
    if task == "backlog":
        q = total = 0
        for arrivals, capacity in pairs:
            q = max(0, min(17, q + arrivals - capacity))
            total += q
        return total
    if task == "union":
        return len({t for a, b in pairs for t in range(a, b)})
    if task != "retry":
        raise KeyError(task)
    todo = [(r, i, 0) for i, (r, _) in enumerate(pairs)]
    heapq.heapify(todo)
    clock = score = 0
    while todo:
        ready, i, k = heapq.heappop(todo)
        clock = max(ready, clock) + 1
        if k < pairs[i][1]:
            heapq.heappush(todo, (clock + (1 << k), i, k + 1))
        else:
            score += (i + 1) * clock
    return score


def suite(task):
    """Fixed independent of model, seed and language. Never send answers to the worker."""
    rng = random.Random("e44/functional/v1/" + task)
    cases = list(PUBLIC[task])
    edges = {
        "backlog": [
            [50, 32, 1, 17],
            [0, 50] * 48,
            [50, 0] * 48,
            [17, 1, 18, 18, 16, 15],
        ],
        "union": [
            [200, 200],
            [0, 200] * 48,
            [i for k in range(48) for i in (k, k + 1)],
            [5, 25, 10, 12, 0, 1, 1, 100],
        ],
        "retry": [
            [0, 4] * 48,
            [20, 0] * 48,
            [0, 1, 2, 0, 2, 1],
            [0, 0, 0, 4, 20, 3, 1, 0],
        ],
    }
    cases.extend(edges[task])
    for n in range(1, 49):
        for _ in range(4):
            xs = []
            for _ in range(n):
                if task == "union":
                    xs.extend(sorted([rng.randrange(201), rng.randrange(201)]))
                elif task == "backlog":
                    xs.extend((rng.randrange(51), rng.randrange(51)))
                else:
                    xs.extend((rng.randrange(21), rng.randrange(5)))
            cases.append(xs)
    return cases


# Each syntax card demonstrates a sum and dynamic array operations, never a task solution.
CARDS = {
    "blood": (
        """priv fn solve(xs: Vec<u64>) -> u64""",
        """Blood 0.0.24. Variables declared with let are assignable. Never use semicolons. Use one statement per line. xs is borrowed. Indices and .len() are u64. Use std.num.min and std.num.max. Vec.filled(n, v) and [] initialize a Vec. Use && and ||. Use an if expression instead of a ternary. Example:
priv fn sum(xs: Vec<u64>) -> u64 {
    let a: Vec<u64> = []
    let i: u64 = 0
    while i < xs.len() {
        a.push(xs[i])
        i += 1
    }
    let total: u64 = 0
    for v in a {
        total += v
    }
    total
}""",
    ),
    "rust": (
        "fn solve(xs: &[u64]) -> u64",
        """Rust 1.75, edition 2021. Index with usize. Use mut for mutable values, min and max as methods. Example:
fn sum(xs: &[u64]) -> u64 {
    let mut a: Vec<u64> = vec![];
    for i in 0..xs.len() { a.push(xs[i]); }
    let mut total = 0u64;
    for v in a { total += v; }
    total
}""",
    ),
    "cpp": (
        "uint64_t solve(const vector<uint64_t>& xs)",
        """C++20. Standard headers and using namespace std already supplied. Index with size_t. Use min and max with matching types. Example:
uint64_t sum(const vector<uint64_t>& xs) {
    vector<uint64_t> a;
    for (size_t i = 0; i < xs.size(); ++i) { a.push_back(xs[i]); }
    uint64_t total = 0;
    for (auto v : a) { total += v; }
    return total;
}""",
    ),
    "python": (
        "def solve(xs: list[int]) -> int:",
        """CPython 3.12. Use list indexing, min and max. Standard library imports permitted inside the function. Example:
def total_sum(xs: list[int]) -> int:
    a = []
    for i in range(len(xs)):
        a.append(xs[i])
    total = 0
    for v in a:
        total += v
    return total""",
    ),
    "js": (
        "function solve(xs)",
        """JavaScript Node.js 18. Use ordinary Number and Array values, Math.min and Math.max. Example:
function sum(xs) {
    const a = [];
    for (let i = 0; i < xs.length; ++i) { a.push(xs[i]); }
    let total = 0;
    for (const v of a) { total += v; }
    return total;
}""",
    ),
}
NAMES = {
    "blood": "Blood",
    "rust": "Rust",
    "cpp": "C++",
    "python": "Python",
    "js": "JavaScript",
}


def prompt(task, lang):
    signature, hint = CARDS[lang]
    examples = "\n".join(f"{xs} -> {oracle(task, xs)}" for xs in PUBLIC[task])
    return f"""Implement a single function in {NAMES[lang]}. Return only its complete definition, without a main function, tests or prose. Use only in-memory operations. No I/O, network, processes, external packages or unsafe code.

{TASKS[task]}
The flat input has 0 to 48 pairs. The empty input returns 0. All results fit ordinary integer arithmetic. Clarity and correctness matter, no speed target.
Examples:
{examples}

Syntax reference:
{hint}

Required signature:
{signature}"""
