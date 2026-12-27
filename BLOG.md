# Qwen4 had a passing Blood function in 9 seconds. My benchmark recorded 33.

I asked a local coding agent to simulate a queue. At each tick, jobs arrive, a server does as much work as it can, and the buffer keeps at most 17 waiting jobs. The function has to return the sum of those end-of-tick queue sizes.

In the first backlog trial in [Blood](https://github.com/anomalyco/blood/releases/tag/v0.0.24), the model sent back a function in **9.36 seconds**. The compiler rejected what I sent it. Two retries later, my controller recorded a pass at **33.03 seconds**.

I kept the raw responses. The first one started like this.

````text
```priv fn solve(xs: Vec<u64>) -> u64 {
    let queue: u64 = 0
    let total: u64 = 0
````

My parser assumed that anything after the opening backticks was a language name. It threw away the function signature. The compiler saw a local variable at the top level and complained. I sent that error back to the model and asked it to fix the code.

The model had no way to see the line I'd deleted.

![The first two trials had passing responses at 9.36 and 9.08 seconds, but the live agent accepted the third answers at 33.03 and 32.57 seconds. The third trial passed without a retry.](figures/timeline.png)

I replayed every answer whose extracted source changed when I kept the first line. Two passed all 1,200 checks. The other seven still failed to compile. All seven used `let mut`, which this Blood compiler rejects.

Across the three backlog trials, the median time to **receive a response that passed on replay** was **9.28 seconds**. The median time to **a live pass** was **32.57 seconds**. The latter includes compilation, testing and retries. I can't subtract those medians and call the difference a speedup. I haven't measured a live run with the revised parser.

## What does it cost to get working code?

I ran [Qwen4-35B-A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B) locally on a 32 GB Apple M5, using the [UD-Q3_K_XL weights](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/tree/3260a77d6f04ad2a5b227b1915b6a1d148140fad/UD-Q3_K_XL) and llama.cpp. The model was warm, thinking was off, and each request started without a prompt cache. Other work was already keeping the GPU busy. These times describe this machine under that load.

I gave the model a signature, a short syntax example, four public examples and up to three attempts. Each attempt had a 1,536-token limit. The controller used [Wattch MCP](https://github.com/chakib-belgaid/wattch/blob/main/docs/mcp.md) to record the trial and ran each submission in a fresh offline Linux container. The model could see compiler errors and public test failures. For a failed hidden case, it learned only that a test failed.

The clock ran from the first request through the final verdict. A pass required all 200 outputs to match. I then checked every accepted function on 1,000 additional inputs with a separately written reference. [All 31 passed](results/e44/verification.txt). That's evidence on three small problems, with no guarantee beyond the tests.

Each cell shows **passes out of three** and the **median seconds to a live pass** among the successes. A dash means no trial passed. The [timing supplement](results/e44/agent-times.md) puts response and verification times side by side for all five languages.

| Language | Bounded backlog | Interval union | Retry scheduler |
|---|---:|---:|---:|
| Blood | 3/3 · 32.57 | 0/3 · — | 0/3 · — |
| Rust | 3/3 · 10.01 | 3/3 · 10.06 | 0/3 · — |
| C++ | 3/3 · 8.77 | 3/3 · 10.80 | 0/3 · — |
| Python | 3/3 · 25.24 | 3/3 · 5.28 | 2/3 · 49.22 |
| JavaScript | 3/3 · 7.67 | 3/3 · 9.00 | 2/3 · 66.24 |

The live controller accepted 26 of 45 trials on the first attempt and 31 by the third. The parser audit recovered two earlier answers in trials that eventually passed anyway. The total stayed at 31.

The interval problem asked for the number of distinct ticks covered by overlapping intervals. In one Blood trial the model wrote `covered[t as usize]`, changed it to `covered[t.to_u64()]` after compiler feedback, then went back to `covered[t as usize]`. The index was already a `u64`. My [control implementation](scripts/e44_parser.py) indexed the array directly with `ticks[t]` and passed.

The retry scheduler was harder. A failed job went back into the queue after an exponentially increasing delay. Jobs ready at the same tick had to respect their original order. Only four trials passed.

![Time spent on the retry scheduler. All Blood, Rust and C++ trials ended unsolved. Two Python trials and two JavaScript trials passed. One C++ trial ran for 159 seconds without a pass.](figures/retry.png)

Across all three tasks, the 14 unsolved trials took **21.8 of the 31.6 minutes** I spent waiting for verdicts. If I reported only the successful times, I'd hide over two thirds of the wait. I had set a minimum of two passes in three for every task and language before attempting a broader comparison. Four combinations missed that bar.

## How fast was the code when I supplied it?

I ran a separate experiment with [five fixed workers](tools/e44/workers). Each generated the same deterministic stream of 33,554,432 integers. One computation tracked a backlog capped at 127. The other put the high byte into one of 256 bins and summed the squared counts. A C reference checked every answer.

I built Blood 0.0.24, Rust 1.100.1 and C++20 with optimization level 3 and full link-time optimization. Rust and C++ targeted the host CPU. Blood used its target defaults. I also ran CPython 3.12.16 and Node.js 26.15.1. Each process warmed up before the clock started.

| Worker | Backlog, median ms | Histogram, median ms |
|---|---:|---:|
| Blood | 75.15 | 40.16 |
| Rust | 77.40 | 39.95 |
| C++ | 80.42 | 41.15 |
| Python | 3,543.32 | 2,629.26 |
| JavaScript | 70.69 | 41.07 |

I only called a difference if all three matched runs agreed on the direction and the median slower-to-faster ratio exceeded 1.10. I couldn't separate Blood from Rust or C++ on either computation by that rule. Three pairs can't establish equivalence.

JavaScript had the lowest median on the short backlog. In a longer control with four requests totaling 1,073,741,824 updates, Node took 5.10 seconds against 1.91 for Blood. The short run alone would have given me a very different impression. I didn't trace the JavaScript engine, so I don't know why the order changed.

## What if I put the worker behind a queue?

I split the backlog work into 4,096 independent jobs, half short and half three times as long. A Python broker sent the same ordered jobs to one persistent worker through a pipe. I let it keep either one job or 32 outstanding. I still had one worker.

| Worker | Jobs/s at 1 | Jobs/s at 32 | p95 at 1, ms | p95 at 32, ms |
|---|---:|---:|---:|---:|
| Blood | 37,440 | 51,744 | 0.046 | 0.812 |
| Rust | 36,755 | 50,044 | 0.053 | 1.009 |
| C++ | 32,131 | 45,830 | 0.060 | 0.969 |
| Python | 1,163 | 1,184 | 1.491 | 30.946 |
| JavaScript | 35,642 | 54,967 | 0.052 | 0.811 |

Latency starts when the broker admits a job and ends when it reads the reply. That includes queueing and the pipe. A single read can collect several replies. These are medians over three runs of a closed-loop service.

![At 32 outstanding jobs the Blood worker completed 1.40 times as many jobs per second while its 95th percentile latency grew 17.16 times. Python saw 1.02 times the throughput and 20.53 times the latency.](figures/queue.png)

For Blood the median paired change was **1.40× throughput and 17.16× p95 latency**. I divided within each matched pair before taking the median, so the ratios can differ from dividing the table columns. This Blood worker finished the batches faster than the C++ worker at both limits under my rule. The comparison with Rust stayed unresolved.

Whether I'd want those extra jobs in flight depends on the deadline. The Blood worker's median p95 stayed under a millisecond at both limits. Python went from 1.49 to 30.95 ms for a 2% throughput gain.

## What could Wattch tell me about energy?

The GPU was [already at 100% median activity](results/e44/preflight/ambient.log) before Qwen4 started. Wattch recorded separate CPU and GPU power estimates from macmon. I integrated them over fixed six-second windows for the short workloads, including the time left after the worker finished. For the longer controls I used ten seconds. Agent windows ran through the verdict.

For the Blood queue, the median CPU estimate went from 26.87 to 26.30 joules. The work took about a tenth of a second inside each six-second window. Almost the entire window was time after the last reply. I wouldn't pick a language on that difference.

I kept all 129 timing results. One Rust backlog trial in the agent experiment missed the sensor cadence check, leaving 128 usable energy windows. Those estimates include other applications. I can't assign the joules to a process.

For my next agent benchmark I'll keep the raw response, the exact source sent to the compiler and the verdict together. If I'd saved only the compiler error, I'd still be blaming the model for a line I deleted.

[Reproduce the measurements](README.md) · [Read the full report and ranges](results/e44/analysis/REPORT.md) · [Inspect all 81 attempts](results/e44/diagnostic/attempts.csv)
