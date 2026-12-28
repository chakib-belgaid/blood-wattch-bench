# Qwen4 wrote passing Blood code in 9 seconds. I measured 33.

*Blood on Apple Silicon · Part 1*

> **December 28 update.** This is the original pilot with the faulty parser. The [corrected trial results](results/e44b/analysis/REPORT.md) cover Qwen4, Muse Glimmer 1.5 and Inkling 2 Mini. The [cross-run comparison](results/e44b/parser-check.md) checks which code reached the judge.

I asked Qwen4 to write a function in [Blood](https://github.com/anomalyco/blood/releases/tag/v0.0.24). The first answer arrived after **9.36 seconds**. My benchmark reported two compilation errors and finally accepted the third answer at **33.03 seconds**.

I compared the first and third functions. Once I removed the Markdown backticks around the first one, **all 416 bytes matched**.

I had been measuring how long it took a coding agent to produce working code in Blood, Rust, C++, Python and JavaScript. Before comparing the languages, I had to find out why I was waiting another 24 seconds for the same answer.

## The line I threw away

The task was to simulate a queue. At each tick, jobs arrive, a server processes as many as it can, and the buffer keeps at most 17 waiting jobs. Return the sum of the queue sizes at the end of each tick.

For example, 25 arrivals and 10 units of capacity leave 15 waiting. At the next tick, no jobs arrive and the server processes four. The answer is 15 + 11 = 26.

Here are the first three lines Qwen4 returned.

~~~~text
```priv fn solve(xs: Vec<u64>) -> u64 {
    let queue: u64 = 0
    let total: u64 = 0
~~~~

My [parser](tools/e44/grader.py) treated everything after the opening backticks on that line as a language name. It discarded the signature. The first line of the function body was now a declaration at the top level.

The compiler complained about `let queue`. I sent the diagnostic back to Qwen4. The model could see its original response and the error. It couldn't see the source file my parser had actually handed to the compiler.

On the second attempt, Qwen4 dropped the backticks and introduced `let mut`. Blood 0.0.24 rejected that syntax. On the third, it returned the original function without the backticks. It passed.

![In two trials, the first answer arrived at 9.36 and 9.08 seconds, but the third answer was accepted at 33.03 and 32.57 seconds. In the third trial the first answer passed at 11.50 seconds.](figures/timeline.png)

I [checked all nine responses](results/e44/parser-audit.txt) affected by this rule. Restoring the first line recovered two passing backlog functions. Both were identical to the ones eventually accepted. The other seven still failed to compile because they used `let mut`.

Across the three Blood backlog trials, the median time to **receive code that passed on replay** was **9.28 seconds**. The median time to **get a pass from the running agent** was **32.57 seconds**. That second clock includes the retries, compilation and testing. The replay tells me what I had at nine seconds. I'd need a new live run to measure how much time a fixed parser saves.

## The 14 failures took 69% of the time

I ran [Qwen4-35B-A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B) locally on a 32 GB Apple M5, using llama.cpp and the [UD-Q3_K_XL weights](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/tree/3260a77d6f04ad2a5b227b1915b6a1d148140fad/UD-Q3_K_XL). The model was already loaded. Thinking and prompt caching were off. The GPU was already busy with other work, so these times describe a shared machine.

I used three tasks, five languages and three seeds. Each [prompt](tools/e44/tasks.py) included a function signature, a short language-specific syntax example and four public examples. Qwen4 had up to three attempts of 1,536 tokens each. The controller used [Wattch MCP](https://github.com/chakib-belgaid/wattch/blob/main/docs/mcp.md) to record the trial. For each submission that reached the judge, I started a fresh offline Linux container to build and run it. Qwen4 received compiler diagnostics and public test failures. Hidden tests returned only a pass or fail.

The clock started with the first request and stopped at the verdict, including container startup. I required all 200 outputs to match. **26 of 45 trials passed on the first attempt and 31 passed by the third.** After timing stopped, I checked each accepted function against 1,000 additional inputs with an independently written reference. [All 31 passed](results/e44/verification.txt).

Each cell shows passes out of three and median seconds to a live pass among successes. A dash means no trial passed.

| Language | Bounded backlog | Interval union | Retry scheduler |
|---|---:|---:|---:|
| Blood | 3/3 · 32.57 | 0/3 · — | 0/3 · — |
| Rust | 3/3 · 10.01 | 3/3 · 10.06 | 0/3 · — |
| C++ | 3/3 · 8.77 | 3/3 · 10.80 | 0/3 · — |
| Python | 3/3 · 25.24 | 3/3 · 5.28 | 2/3 · 49.22 |
| JavaScript | 3/3 · 7.67 | 3/3 · 9.00 | 2/3 · 66.24 |

Restoring the missing lines didn't turn any of the six unsolved Blood trials into a pass.

For interval union, I asked for the number of distinct ticks covered by overlapping intervals. In one Blood trial Qwen4 wrote `covered[t as usize]`, changed it to `covered[t.to_u64()]` after compiler feedback, then went back to `covered[t as usize]`. The index was already a `u64`. My [control implementation](scripts/e44_parser.py) indexed the array directly with `ticks[t]` and passed.

The retry scheduler was harder across languages. Failed jobs became eligible again after exponentially increasing delays. Jobs with the same ready time had to run in their original order. Only four of 15 trials passed.

![Each line is one retry scheduler trial. Blood, Rust and C++ each finished with zero passes. Python and JavaScript each had two passes. One C++ trial ran for 159 seconds without a pass.](figures/retry.png)

The 14 unsolved trials took **21.8 of the 31.6 minutes** inside the agent loop. That's the cost I'd hide if I reported only the [time to a successful answer](results/e44/agent-times.md). I had set a minimum of two passes in three for every task and language before attempting a broader comparison. Four combinations missed it.

## How fast was Blood when I supplied the code?

I also wanted to know how much the choice of language mattered once the code worked. For that experiment I used [five fixed workers](tools/e44/workers), separate from the functions Qwen4 wrote. Each processed the same deterministic stream of 33,554,432 integers. One computation tracked a backlog, this time capped at 127. The other used the high byte to select one of 256 bins and returned the sum of the squared counts. A separate [C program](tools/e44/workers/oracle.c) checked every answer.

I compiled the native workers at optimization level 3 with full link-time optimization, using Blood 0.0.24, Rust 1.100.1 and Apple Clang 21 for C++20. Rust and C++ targeted the host CPU. Blood used its target defaults. I also ran CPython 3.12.16 and Node.js 26.15.1. Each process warmed up before timing started.

| Worker | Backlog, median ms | Histogram, median ms |
|---|---:|---:|
| Blood | 75.15 | 40.16 |
| Rust | 77.40 | 39.95 |
| C++ | 80.42 | 41.15 |
| Python | 3,543.32 | 2,629.26 |
| JavaScript | 70.69 | 41.07 |

Before measuring, I decided to call a difference only if all three matched runs agreed on the direction and the median slower-to-faster ratio exceeded 1.10. I couldn't separate Blood from Rust or C++ on either computation by [that rule](experiments/exp44.md). Three pairs can't establish equivalence.

JavaScript had the lowest median on the short backlog. In a longer control with four requests totaling 1,073,741,824 updates, Node took 5.10 seconds against 1.91 for Blood. I didn't trace the JavaScript engine, so I don't know why the order changed.

## One worker, 32 outstanding jobs

I split the backlog work into 4,096 independent jobs. Half took 4,096 updates and half took 12,288. A Python broker sent the same ordered jobs through a pipe to one persistent worker. In one run the broker waited for every reply before sending the next job. In the other, it could keep 32 jobs outstanding.

| Worker | Jobs/s at 1 | Jobs/s at 32 | p95 at 1, ms | p95 at 32, ms |
|---|---:|---:|---:|---:|
| Blood | 37,440 | 51,744 | 0.046 | 0.812 |
| Rust | 36,755 | 50,044 | 0.053 | 1.009 |
| C++ | 32,131 | 45,830 | 0.060 | 0.969 |
| Python | 1,163 | 1,184 | 1.491 | 30.946 |
| JavaScript | 35,642 | 54,967 | 0.052 | 0.811 |

Latency starts when the broker admits a job and ends when it reads the reply. That includes queueing and the pipe. A single read can collect several replies. The table shows medians across three runs, including the median of the three 95th percentiles.

![At 32 outstanding jobs the Blood worker achieved 1.40 times the throughput and 17.16 times the p95 latency. Python reached 1.02 times the throughput and 20.53 times the p95.](figures/queue.png)

Blood processed **1.40× as many jobs per second** at **17.16× the p95 latency**. I divided within each matched pair before taking the median, so those ratios can differ from dividing the table columns. This Blood worker finished the batches faster than the C++ worker at both limits under my rule. The comparison with Rust stayed unresolved.

Would I keep the extra jobs in flight? For Blood, the median p95 stayed under a millisecond at both limits. For Python, I'd be going from 1.49 to 30.95 ms for a 2% throughput gain.

## What Wattch could measure

Before I loaded Qwen4, [median GPU activity was already 100%](results/e44/preflight/ambient.log). Wattch recorded separate CPU and GPU power estimates from [macmon](https://github.com/vladkens/macmon/releases/tag/v0.12.3). I integrated them over six-second windows for the short workloads and ten seconds for the long controls. Agent windows ran through the verdict.

For Blood, the median CPU estimate went from 26.87 to 26.30 joules as I increased the queue limit. The worker finished in about a tenth of a second. Almost all of each six-second window came after the last reply.

I kept all 129 timing results. One Rust backlog trial in the agent experiment failed the sensor cadence check, leaving 128 usable energy windows. Those estimates include other applications. I wouldn't use them to rank the languages by energy.

## Check the two answers yourself

The distinction I'll keep in future benchmarks is simple. Save what the model returned, what the compiler received and what the tests reported. A compiler error alone would have pointed me at the wrong line of code.

The [repository](https://github.com/chakib-belgaid/blood-wattch-bench) includes the recorded responses, verdicts and traces. With Python 3.12 you can reproduce the reports offline after cloning. The replay reads generated code as data and never executes it.

```sh
git clone https://github.com/chakib-belgaid/blood-wattch-bench.git
cd blood-wattch-bench
python3.12 -B scripts/replay.py out/replay
```

To compare the first and third answers in the two affected backlog trials, run this from the same directory.

~~~~python
import json
from pathlib import Path

cells = Path("out/replay/data/agent/cells")
for seed in (4401, 4402):
    trial = json.loads((cells / f"{seed}-backlog-blood.json").read_text())
    replies = []
    for attempt in trial["attempts"]:
        message = attempt["reply"]["choices"][0]["message"]
        replies.append(message["content"])
    first = replies[0].removeprefix("```").removesuffix("\n```")
    print(seed, len(first.encode()), first == replies[2])
~~~~

```text
4401 416 True
4402 416 True
```

[Full report and ranges](results/e44/analysis/REPORT.md) · [All 81 attempts](results/e44/diagnostic/attempts.csv) · [Measurement protocol](experiments/exp44-method.md)
