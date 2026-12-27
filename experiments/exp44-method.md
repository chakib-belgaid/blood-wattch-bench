# E44 measurement and reproduction guide

[Registered decision](exp44.md) · [Workers](../tools/e44/workers) · [Prompts and tests](../tools/e44/tasks.py) · [Replay](../scripts/analyze-44-blood.py)

> **Read before replicating.** This is the original experiment. Its code-block parser can discard a function signature on the same line as the opening fence. The [timing supplement](../results/e44/agent-times.md) separates answer receipt from live acceptance. The [audit](../scripts/e44_parser.py) rechecks the affected submissions without changing the registered run.

## What is compared

The first two experiments use hand-written programs. The third uses fresh model outputs. Never infer the performance of model-written code from the first two.

| Stage | What stays fixed | Endpoint |
|---|---|---|
| Computation | Identical workload, seed and output rule per block | Last response received after releasing the first job |
| Service | Identical ordered jobs per block, common FIFO broker, one persistent process | Last response, throughput and individual time in system |
| Agent | Same task descriptions, example policy, inference deployment and attempt limit | First complete test pass, or explicit unsolved result |

### Computation and service

All implementations generate unsigned words with the same recurrence. Given a 32-bit seed, update the state as `x = (1664525 * x + 1013904223) mod 2^32` before using it. The generator is deterministic and is part of the timed work. Two computations use different parts of its output.

* **Backlog** starts at zero. Add the high four bits, subtract seven and bit 20, then clamp the result to [0, 127]. Accumulate every end-of-tick backlog.
* **Bins** increments one of 256 counters using the high byte. Return the sum of squared counts. The C reference updates the score by `2h + 1` on the next visit to a bin with previous count `h`. It also computes backlog by serving available jobs, with remaining jobs capped after service.

The primary request contains 33,554,432 updates. In the queue versions, the same count is spread over 4,096 independent backlog jobs with their own seeds and initial state. Half contain 4,096 updates and half 12,288, shuffled once per seed. The two queue depths share an identical request list. The one large computation and the queue have equal update counts but different state boundaries. They do not have the same answer.

A Python broker sends one text line per job through a pipe. It records admission before writing, keeps a FIFO of outstanding IDs and timestamps, and frees a slot when a complete reply arrives. At most one or 32 jobs can be outstanding, including the job in service. The worker reads input and flushes responses in order. A batch read can timestamp several responses together. A job's latency includes queueing and IPC, measured from admission to the read containing its newline. The p95 is the nearest-rank observation within one block. The summary takes the median of those block percentiles. This setup measures closed-loop throughput. It says nothing about network transport, persistent brokers, retries, parallel consumers or latency under fixed arrival rates.

Each fresh process first runs 16 checked warm-up requests, alternating the two kernels at 32,768 updates each. Timing excludes startup, build, warm-up, input generation and comparison against reference outputs. The compiler settings for the native binaries are recorded under `runtime/bin/build.json`. All three use optimization level 3 and full LTO. Rust and C++ also target the host CPU. Blood uses the compiler's target defaults. CPython uses ordinary Python integers, and Node uses bitwise integer operations and a typed histogram. These are specific implementations, with no search for the fastest possible variant.

Each longer control sends four sequential jobs of 268,435,456 updates, each with a separate seed. Only the native workers and Node run these controls. The purpose is to check whether short measurements survive larger work and JIT effects. Compare like cases across languages. For pair A/B use elapsed milliseconds A divided by B within each seed. Describe a directional difference only with all three pairs on the same side of one and a median slower/faster ratio strictly above 1.10. Three observations do not support a claim of equivalence or a population confidence interval.

### Coding agent

Run one warm, loopback-only llama.cpp server and one client with an 8,192-token context and no prompt cache. Use [Qwen4-35B-A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B) in non-thinking mode and the [pinned Unsloth GGUF](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/tree/3260a77d6f04ad2a5b227b1915b6a1d148140fad/UD-Q3_K_XL). Model digests, sampling settings and caps are in [agent.toml](../tools/e44/agent.toml). Seeds are 4401, 4402 and 4403 for each task and language. Each retry adds 10,000 to the seed. The model sees a language-specific syntax example and signature, and the same specification and four public input/output examples for a task. Prompt sizes and model familiarity can differ. The model writes only the function. Fixed scaffolds perform I/O.

For each of three tasks, there are 200 test invocations in a single fresh process, including four public examples. The suite deliberately exercises ties, overlaps and edge conditions. It is not a sample of 200 independent problems. The controller checks every output. The additional examples are held out of the model's prompts. The model can receive a truncated compiler diagnostic, public failure or generic failure message before trying again. A single fenced code block is accepted. No human or harness repairs the code. A length stop consumes an attempt. A full pass ends the trial. A response timeout ends the trial unsolved.

Each answer goes to a new unprivileged Linux container by stdin. No host files are mounted. The container has no external network, no added capabilities, a read-only root, two disposable scratch filesystems, one CPU, a memory limit and a process limit. The controller keeps expected answers outside the container. Compiler and program time limits are 25 and 4 seconds. The Docker operation has a 45-second bound. An infrastructure fault invalidates the run rather than becoming a model failure. Never execute saved submissions directly on the host.

Time starts before the first prepared request is sent and ends after the verdict. It includes local HTTP, all retries, creating the container, compiling, running, grading and controller work. It excludes loading the model, starting MCP capture and recording the terminal artifact. Token counts are server-reported. First-pass and final success rates precede conditional time to pass. Time spent includes unsolved trials. No zero or imputed timeout substitutes for missing time to pass. One task reaching fewer than two passes out of three in any language stops the proposed larger five-language agent comparison.

### Measurement windows

The agent controller calls the actual [Wattch MCP](https://github.com/chakib-belgaid/wattch/blob/main/docs/mcp.md) tools over stdio. Every trial lists or uses verified sources, starts a capture, runs the external operation, stops, inspects and validates the artifact. The model has no direct access to hardware or MCP. A small unprivileged adapter built on wattch-daemon forwards the raw [macmon 0.12.3](https://github.com/vladkens/macmon/releases/tag/v0.12.3) CPU and GPU estimates plus a recorder row ID. It runs no energy calculation. The native sample interval is unavailable, so the descriptors preserve gauges. The MCP poll interval is 20 ms, while fresh source updates are nominally 100 ms apart. Empty batches contain no energy evidence. A deterministic test daemon would not measure the workload.

A sidecar retains the original timestamp and delivery offset on the host monotonic clock. The replay verifies frame order, the start and end events, terminal coverage, descriptor identity, sequence numbers and raw values against those rows. It treats each reported wattage as an estimate over the preceding timestamp interval. The integral weights partial intervals by overlap. CSV columns give the estimate and sensitivities when both edge intervals are dropped or included in full. Those are allocation sensitivities, not sensor accuracy bounds.

Gross CPU and GPU joules remain separate. Runtime comparisons use equal work in 6-second slots, or 10 seconds for the longer control, including any unused time. Divide queue slot joules by 4,096 for energy per completed job. Agent windows end at the verdict, cover different amounts of generated work and include the model, sandbox, other applications and monitoring. Exclude an energy window for a missed slot, wake slip exceeding 25 ms, missing sample links, unplugging, clock steps outside 40–175 ms, delivery offsets outside −2 to 45 ms, invalid power, insufficient bracketing or fewer than ten full observations. Retain the timing and the reason. No domain summation, baseline subtraction, process attribution or wall-power claim. Before-run power, charging, temperatures and activity give context for the shared host. CPU scheduling, thermal control and unrelated activity are uncontrolled.

## Reproduce locally

The offline audit needs Python 3.12 and no hardware access. For a fresh measurement use Apple Silicon, macOS 15 or later, Clang 16+, stable Rust and Cargo, Node.js, Python 3.12, Docker Desktop and llama.cpp with Qwen4 support. Use AC power, a quiet host, and a fresh output folder. Do not start a second experiment during a measurement. The paths below are relative to the repository root. Never run this as root.

1. Install the verified tools. The optional model switch downloads about 31 GB of weights and builds the disposable Linux judge. It does not install a system daemon.

```sh
export E44="$PWD/out/e44"
python3.12 -B tools/e44/setup_mac.py "$E44" --model
export PATH="$E44/blood-dist:$E44/binroot/bin:$E44/target/release:$PATH"
export MACMON="$E44/sensor/macmon"
export CARGO_TARGET_DIR="$E44/target"
```

2. Check controls. The calibration is deliberately unscored. Stop if a command fails. A full calibration runs all implementations.

```sh
cargo test --locked --manifest-path tools/e44/bridge/Cargo.toml
python3.12 -B tools/e44/meter.py "$E44/check"
python3.12 -B tools/e44/audit.py "$E44/check"
python3.12 -B tools/e44/runtime.py "$E44/calibration" --calibrate
E44_DOCKER=1 E44_TRACE="$E44/check" E44_BIN="$E44/calibration/bin" \
  python3.12 -B -m unittest discover -s tests -p 'test_e44*.py'
python3.12 -B tools/e44/agent.py "$E44/preflight" "$E44/weights" --preflight
```

3. Run sequentially. The runtime stage must finish before the model is loaded. Each controller refuses to overwrite a run directory. The report directory must also be fresh.

```sh
mkdir -p "$E44/data"
caffeinate -i python3.12 -B tools/e44/runtime.py "$E44/data/runtime"
caffeinate -i python3.12 -B tools/e44/agent.py "$E44/data/agent" "$E44/weights"
python3.12 -B scripts/analyze-44-blood.py "$E44/data" "$E44/analysis"
```

The method digest covers the entire `tools/e44` directory. Keep downloads, caches and Cargo build targets elsewhere. The replay rejects changed sources and incomplete schedules. It never runs generated code. Fresh builds may use different OS packages, compiler versions or hardware. Compare environment metadata before interpreting a replication.

## Independent verification after the clock stops

Once the agent cohort is frozen and the model has exited, recompile each first passing source in a fresh container using the same judge image. Check 1,000 distinct additional inputs per task, excluding all timed inputs. Half are two-pair cases from small boundary grids. The remainder combine those boundary cases into longer lists. The independent oracles use list operations, sorted interval merging and a tick-by-tick scheduler. They differ from the timed formulas, set union and heap scheduler. A failure prevents a stronger correctness claim. This check never changes elapsed time or supplies repair feedback.

```sh
python3.12 -B scripts/verify-44-blood.py "$E44/data/agent" "$E44/data/verification"
python3.12 -B scripts/verify-44-blood.py "$E44/data/agent" "$E44/data/verification" --replay
```
