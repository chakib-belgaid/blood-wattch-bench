# Blood × Wattch

Three experiments on one Apple M5 compare Blood 0.0.24, Rust, C++, CPython and Node.js. The first two run hand-written workers. The last measures a local Qwen4 coding agent from request to first test pass.

| Question | Result |
|---|---|
| Did Blood outrun optimized Rust or C++? | Neither deterministic workload cleared the registered 10% separation rule against either native implementation. |
| What did a deeper queue buy? | With one Blood worker, raising the limit from 1 to 32 outstanding jobs increased throughput 1.40× and p95 latency 17.16× by median paired ratio. |
| How often did Qwen4 produce passing code? | 31 of 45 trials. Every accepted answer passed 1,000 additional cases. A parsing bug delayed recognition of two correct Blood answers. |

**Read the [blog draft](BLOG.md), [agent timing comparison](results/e44/agent-times.md) and [full report](results/e44/analysis/REPORT.md).** Host GPU activity was already saturated before the model started. The CPU and GPU estimates describe this shared machine.

## Reproduce the results

Use Python 3.12. The replay verifies checksums, Wattch traces, recorded test results, repair paths and report bytes. It runs offline, with no model, Docker, privileges or third-party Python packages. Give it a new output directory.

```sh
python3.12 -B scripts/replay.py out/replay
```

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
