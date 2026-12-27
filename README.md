# Blood × Wattch

[**Read Part 1**](BLOG.md) · [Agent timings](results/e44/agent-times.md) · [Full results](results/e44/analysis/REPORT.md) · [Method](experiments/exp44-method.md)

A local Qwen4 agent returned a passing [Blood](https://github.com/anomalyco/blood) function in **9.36 seconds**. The controller accepted an identical function at **33.03 seconds**. The [parser audit](results/e44/parser-audit.txt) shows where the first answer went missing.

![Time from the first request to the first passing response and to the live verdict in each Blood backlog trial](figures/timeline.png)

## What the pilot measured

I compared Blood 0.0.24, optimized Rust, optimized C++20, CPython and Node.js on one Apple M5. Three paired blocks covered two deterministic computations and a single-worker FIFO service. A separate set of 45 trials measured the Qwen4 agent through Wattch MCP.

| Question | Result |
|---|---|
| Did Blood outrun optimized Rust or C++? | Neither deterministic workload cleared the registered 10% separation rule against either native implementation. |
| What did a deeper queue buy? | With one Blood worker, raising the limit from 1 to 32 outstanding jobs increased throughput 1.40× and p95 latency 17.16× by median paired ratio. |
| How often did Qwen4 produce passing code? | 31 of 45 trials. Every accepted answer passed 1,000 additional cases. Four task and language combinations missed the minimum pass rate for a larger comparison. |

**Scope.** The 9.36 seconds end at response receipt, confirmed later by replay. The 33.03 seconds include retries and verification. Host GPU activity was already saturated before the model started. The separate CPU and GPU estimates describe this shared machine. One of 129 energy windows failed the cadence check.

## Reproduce the results

Use Python 3.12. The replay verifies checksums, Wattch traces, recorded test results, repair paths and report bytes. It runs offline, with no model, Docker, privileges or third-party Python packages. Give it a new output directory.

```sh
git clone https://github.com/chakib-belgaid/blood-wattch-bench.git
cd blood-wattch-bench
python3.12 -B scripts/replay.py out/replay
```

A successful replay ends with `All measured and diagnostic reports match byte for byte.`

For a second check, compile the trusted [C reference](tools/e44/workers/oracle.c) with a C17 compiler and regenerate all 24,606 expected answers. This step is separate from the Python-only replay.

```sh
python3.12 -B scripts/check_reference.py out/replay
```

The [method](experiments/exp44-method.md) explains how to rerun hardware trials. [Decision record](experiments/exp44.md) describes the thresholds and scope. The controller's [original extraction rule](tools/e44/grader.py) is frozen for reproducibility. Use the [separate diagnostic](scripts/e44_parser.py) when interpreting its failures.

## Evidence map

* [Source code for computation and queue jobs](tools/e44/workers) and [worker controller](tools/e44/runtime.py).
* [Coding tasks](tools/e44/tasks.py), [agent settings](tools/e44/agent.toml) and [isolated judge](tools/e44/judge).
* [Wattch MCP controller](tools/e44/meter.py), [raw telemetry adapter](tools/e44/bridge) and [offline audit](tools/e44/audit.py).
* [Trial CSV](results/e44/analysis/agent.csv), [attempts](results/e44/diagnostic/attempts.csv), [independent verification](results/e44/verification.txt) and [full archives](results/e44/evidence).

The archives contain model responses as **untrusted data**. The offline replay reads them without running them. Only the disposable container workflow should execute submissions. The weights, toolchain binaries and local server logs are excluded.

## Article figures

The [plotting script](scripts/figures.py) reads the recorded CSVs and writes the three PNGs in `figures/`. Regenerating the plots is optional and separate from the byte-for-byte data replay.

```sh
uv run --no-project --python 3.12 --with matplotlib==3.11.2 python -B scripts/figures.py
```
