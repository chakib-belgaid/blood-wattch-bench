# Blood × Wattch

[Six-language results](results/e44c/REPORT.md) · [Raw recordings](results/e44c/evidence/) · [Code](tools/e44c/) · [Method](experiments/exp44c.md) · [Replay all three rounds](#replay-the-experiments)

How long does a local coding agent take to produce code that passes the tests? How fast do hand-written programs run on the same inputs? This repository contains the tasks, six worker implementations, judge, recordings, analysis and offline replay for [Blood](https://github.com/anomalyco/blood), [Rattle](https://github.com/anthropics/rattle), Rust, C++20, Python and JavaScript.

**161 of 216 coding trials passed.** The 55 unsolved trials accounted for 55.5% of the wait. The [trial records](results/e44c/analysis/trials.csv) include those failures, and the [attempt log](results/e44c/analysis/attempts.csv) includes all 349 requests. Separately, [102 worker trials](results/e44c/analysis/runtime.csv) produced 147,612 replies that matched the [C reference](tools/e44/workers/oracle.c).

## Reproduce the six-language tables

After cloning, the replay uses Python 3.12 and the standard library. It runs offline, treats generated code as data and requires no model weights or lab access. Use a fresh output directory.

```sh
git clone https://github.com/chakib-belgaid/blood-wattch-bench.git
cd blood-wattch-bench
python3.12 -B -m tools.six_languages out/six
diff -ru results/e44c/analysis out/six
```

The last line of the replay should read `161 of 216 trials confirmed`. An empty diff means the 11 CSVs and [summary](results/e44c/analysis/summary.json) match byte for byte. The [raw data guide](results/e44c/evidence/README.md) shows how to follow a failed compilation through a successful retry and how to inspect a worker’s FIFO timings.

The public copy preserves requests, final replies, timings, test outputs and Wattch traces. The [export ledger](results/e44c/public-export.json) documents the privacy edits. [New measurements](experiments/exp44c.md#running-it-again) require the model weights, a configured lab and an isolated judge.

## Six languages on a Linux judge

An Apple M5 served Qwen4, Muse Glimmer 1.5, Inkling 2 Mini and the same Inkling model with the Thinkingless adapter. An Intel Core i7-11700F tested their answers in isolated Linux sandboxes and ran the hand-written workers. Each language had 36 coding trials. Rattle ran with `--unproved`.

**More passes and shorter times are better.** The last two columns measure the hand-written workers, with 33,554,432 updates per run and the median of three seeds.

| Language | First try | By third try | Fixed backlog (ms) | Histogram (ms) |
|---|---:|---:|---:|---:|
| Blood | 21/36 | 24/36 | 50.13 | 32.59 |
| Rattle, without proofs | 13/36 | 25/36 | 42.30 | 32.43 |
| Rust | 25/36 | 27/36 | 43.31 | 32.44 |
| C++20 | 26/36 | 27/36 | 49.75 | 32.32 |
| CPython | 28/36 | 29/36 | 5,209.53 | 3,340.23 |
| Node.js | 28/36 | 29/36 | 48.78 | 33.29 |

Rattle finished both backlog sizes sooner than Blood. The [paired comparisons](results/e44c/analysis/worker-pairs.csv) could not separate Rattle from Rust on any of the six workloads. All 161 accepted functions passed another 1,000 disjoint inputs each. In [17 of 72 groups](results/e44c/REPORT.md) fewer than two of three trials passed. The agent findings apply to these tasks and configurations.

<img src="figures/e44c-workers.svg" width="600" alt="Long backlog and FIFO throughput on Linux. At 32 jobs outstanding the 95th percentile wait rose by 19.2× to 27.3× across the six workers.">

The [trial outcomes](figures/e44c-outcomes.svg), [paired Thinkingless changes](figures/e44c-thinkingless.svg) and [reply-to-verdict waits](figures/e44c-feedback.svg) come from the same recordings. To regenerate all four charts from the tables with Python 3.12, run `python3.12 -B scripts/e44c_figures.py out/figures`.

## Earlier Mac experiments

The earlier five-language experiments used a different judge and model server build. Their times stay separate from the six-language results above.

How long does a local coding agent take to produce a passing [Blood](https://github.com/anomalyco/blood) function? On a bounded queue, **Qwen4 took 7.56 seconds** from the first request to the verdict, by median. It solved that problem on all three seeds. **Muse Glimmer 1.5 passed all nine Blood trials**, including the interval and scheduling problems. Inkling 2 Mini passed six.

<img src="figures/timing.svg" width="600" alt="Median seconds to a Blood pass. Qwen4 solved the queue in 7.56. Glimmer took 60.22 for the queue, 63.78 for intervals and 111.52 for the scheduler. Inkling took 95.14 for the queue and 149.31 for intervals. Other groups had no passes.">

### Three models, five languages

I ran 135 trials on a 32 GB Apple M5, with a warm local llama.cpp server and Wattch MCP. Each deployment got the same three problems in Blood, Rust, C++20, Python and JavaScript with three seeds. The agent could try up to three times. Each attempt had a 1,536-token limit including reasoning.

| Model | First try | By third try | Blood only | Blood queue reply | Blood queue verdict |
|---|---:|---:|---:|---:|---:|
| Qwen4-35B-A3B | 28/45 | 31/45 | 3/9 | 5.73 s | 7.56 s |
| Muse Glimmer 1.5 30B | 44/45 | 44/45 | 9/9 | 56.78 s | 60.22 s |
| Inkling 2 Mini | 27/45 | 30/45 | 6/9 | 93.43 s | 95.14 s |

Both medians start at the initial request. **Reply** ends when the passing answer arrives. **Verdict** includes checking it in a fresh Linux container. Both include any earlier failed attempts. Each of the 105 accepted submissions matched all 200 test outputs and another 1,000 disjoint cases checked with a separate reference implementation.

<img src="figures/outcomes.svg" width="600" alt="Outcomes by seed. All 45 queue trials passed, 42 of 45 interval trials passed and 18 of 45 scheduler trials passed. The open circles show the six trials that needed another attempt.">

The 30 unsolved trials took **99.33 of 184.26 minutes**. Across all deployments, [67 retries added six passes](results/e44b/retries.md). All 45 Inkling scheduler attempts reached the token limit with empty final text. Yet in two other Blood trials, [Inkling passed on the next try after an empty answer](results/e44b/retries.md#after-an-empty-answer).

Nine of 45 model, task and language combinations missed the minimum of two passes in three for a larger study. [Matched comparisons](results/e44b/analysis/paired.csv) apply only where both deployments passed all three seeds. The shared host and 17 rejected energy windows limit the power analysis.

### What the parser changed

The [pilot parser](tools/e44/grader.py) discarded a function signature on the same line as the opening Markdown backticks. The [corrected parser](tools/e44b/source.py) keeps it. For each of the three Qwen4 Blood queue trials, the initial request and reply text matched the earlier run. In two cases the pilot accepted the same 416 bytes on attempt three. This time all three passed on attempt one.

<img src="figures/parser.svg" width="600" alt="Qwen4 Blood queue verdicts in seconds. From 33.03 to 9.41, 32.57 to 7.26 and 11.50 to 7.56. Only the first two had lost a signature.">

Even the third trial was faster on the second night. Background GPU activity changed. The [byte comparison](results/e44b/parser-check.md) explains the four retries, but the elapsed-time difference cannot isolate the parser’s effect. The [original 45 Qwen4 trials](results/e44/agent-times.md) remain separate from the new 135.

### How fast did the programs run?

The [worker experiments](experiments/exp44-method.md) used hand-written programs. I compiled Blood 0.0.24, Rust and C++ at optimization level 3 with full link-time optimization, and ran CPython and Node.js on the same inputs.

* **Fixed work.** For 33,554,432 updates, Blood took a median 75.15 ms for the backlog and 40.16 ms for the histogram. Neither computation [separated Blood from Rust or C++](results/e44/analysis/paired.csv) under the three-pair, 10% rule.
* **One FIFO worker.** With 4,096 jobs, increasing the outstanding limit from one to 32 raised Blood throughput 1.40× and p95 latency 17.16× by median paired ratio. [Latency includes waiting and reading the response](results/e44/analysis/runtime.csv).

## Replay the experiments

From the same checkout, use Python 3.12 and another fresh output directory. The replay works without Docker, privileges or third-party Python packages.

```sh
python3.12 -B scripts/replay.py out/replay
```

The replay takes in all three rounds. A successful replay ends with `All measured and diagnostic reports match byte for byte.` It verifies checksums, Wattch traces, requests, submitted code, recorded outputs and feedback. The method guides for the [Mac](experiments/exp44b.md) and [six-language](experiments/exp44c.md) runs cover the clocks, the hardware prerequisites and the limits of replay.

To recompute all 24,606 expected worker answers using a fresh build of the [independent C reference](tools/e44/workers/oracle.c), run the following command with a C17 compiler installed.

```sh
python3.12 -B scripts/check_reference.py out/replay
```

## Evidence and tools

* [Six-language code](tools/e44c/), [Rattle worker](tools/e44c/worker.rt), [other five workers](tools/e44/workers/), [model versions](tools/e44c/roster.toml), [raw data guide](results/e44c/evidence/README.md) and [all six-language tables](results/e44c/analysis/).
* [Original pilot](BLOG.md), [parser check](results/e44b/parser-check.md) and [corrected Mac results](results/e44b/analysis/REPORT.md).
* [All trials](results/e44b/analysis/trials.csv), [all attempts](results/e44b/analysis/attempts.csv), [medians and ranges](results/e44b/analysis/cells.csv) and [totals](results/e44b/analysis/summary.json).
* [Model revisions and digests](tools/e44b/experiment.toml), [tasks and syntax examples](tools/e44/tasks.py), [controller](tools/e44b/trial.py) and [isolated judge](tools/e44/judge).
* [Wattch MCP controller](tools/e44/meter.py), [telemetry adapter](tools/e44/bridge), [worker programs](tools/e44/workers) and [runtime controller](tools/e44/runtime.py).
* [Follow-up archives](results/e44b/evidence) and [pilot archives](results/e44/evidence). Final replies, token counts, test records and traces are included. The [public export](results/e44b/public-export.json) omits private reasoning fields. Model weights, binaries and server logs are excluded.
* [Follow-up SVGs](scripts/results_figures.py) regenerate with `python3.12 -B scripts/results_figures.py`. The [pilot PNGs](scripts/figures.py) use Matplotlib 3.11.2.
