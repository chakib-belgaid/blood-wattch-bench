# Blood and Rattle on the same six-language workload

**Proof.** All 102 trusted worker trials and 216 model trials are recorded. The judge initially accepted 161 functions. All 161 passed 1,000 additional, disjoint inputs apiece, using a second implementation for expected outputs. No infrastructure failures or invalidated acceptances. The [public recordings](evidence/) reproduce all 12 [analysis files](analysis/) byte for byte. The [frozen method and input hashes](preflight/method.json) predate scoring. The [method page](../../experiments/exp44c.md) describes the checked inputs and the [privacy edits](public-export.json).

**Decision under the registered rule.** Treat the agent results as case studies. Seventeen of 72 task, language and deployment groups had fewer than two confirmed passes in three trials. Only two of 12 [Blood versus Rattle comparisons](analysis/language-pairs.csv) met the speed rule, both favoring Rattle with Glimmer, for the queue and the scheduler. Four were unresolved and six lacked complete coverage. This gives no general ranking.

## What the timer measured

**Proof.** Wattch MCP recorded the trials. The 32 GB Apple M5 ran llama.cpp b13721, one warm model at a time. The Intel Core i7-11700F ran the disconnected worker repeat and later received agent submissions over SSH. Of 349 attempts, 225 reached a fresh unprivileged Linux sandbox with loopback only. Compilation failed in 28 cases. The client timed each trial from the first request with one monotonic clock. Receipt ends at the passing reply. The verdict also includes the last submission, transport, compilation where applicable and functional tests. Both include prior failures. Model loading, warmup, cooldown, compiler bootstrap and the independent retest fall outside both intervals. Failures have elapsed time and no passing time.

**Proof.** There were three seeds per task and language. The initial functional suite has 200 cases including four public examples. The controller allowed up to three attempts of 1,536 generated tokens each. It rejected responses that reached the cap before submission. All Rattle submissions and workers used `--unproved`. These data give no formal guarantees and measure no proof work. The native [bootstrap](bootstrap.txt) took 141 min 50.658 s once. The last two compiler stages agreed byte for byte.

## How long the agent took

**Proof.** Each [deployment](analysis/summary.json) had 54 trials. A pass had to survive the extra tests. Seconds are separate medians among passes. Total minutes include all attempts and failed trials. Failure minutes are part of the total.

| Deployment | First | Passed | Failed | Receipt s | Verdict s | Failed min | Total min |
|---|---:|---:|---:|---:|---:|---:|---:|
| Qwen4-35B-A3B | 28 | 36 | 18 | 5.60 | 6.41 | 17.19 | 24.79 |
| Muse Glimmer 1.5 30B | 54 | 54 | 0 | 44.11 | 45.53 | 0 | 48.76 |
| Inkling 2 Mini | 28 | 35 | 19 | 40.68 | 41.01 | 66.53 | 101.60 |
| Inkling with Thinkingless | 31 | 36 | 18 | 35.78 | 37.76 | 63.06 | 89.41 |

**Proof.** The sets of successful tasks differ. In the 349 [attempts](analysis/attempts.csv), 141 [trials](analysis/trials.csv) passed on the first attempt and 20 more after 133 retries. The 55 failed trials consumed 8,807.25 of 15,873.36 seconds, or 55.5%. There were 123 token-limit endings, 28 compile failures, 22 public mismatches, 12 execution failures, two further mismatches, one format rejection and 161 passes. Of the limit endings, 117 had no final text.

**Proof.** Across 36 trials per language the first and final counts were Blood 21 → 24, Rattle 13 → 25, Rust 25 → 27, C++ 26 → 27, CPython 28 → 29 and Node.js 28 → 29. For Qwen4 on the interval task the three first Rattle submissions used `falseu8` and failed compilation. All three next attempts passed. All nine corresponding Blood attempts failed compilation. See the [per-task outcomes](analysis/cells.csv) and preserved source and diagnostics under the three Qwen4 agent archives.

### Inkling with and without Thinkingless

**Proof.** The [community adapter](https://huggingface.co/Ash-Eriga/Inkling-2-Mini-Thinkingless-GGUF/blob/aa4c6548d0b6da0ad8a0d250276aebd72308116c/README.md) was the only adapter loaded. The two configurations used the same Inkling 2 Mini UD-Q3_K_XL base, the same reasoning effort of `none` and the same sampling settings. The [live checks](preflight/model-controls.json) and each block's server receipt verify adapter scale 1. The base ran first in two seeds.

**Proof.** Of the 54 [matched pairs](analysis/thinkingless.csv), both passed 35, Thinkingless alone passed one (Rattle intervals, seed 4403), the base alone passed none and neither passed 18. Those 18 pairs cover the scheduler. All 108 scheduler attempts across the two configurations hit the cap with empty final text. Over the 35 joint successes, the adapter reached a verdict sooner in 28, with a median paired saving of 10.91 s. The full 54-trial totals differed by 731.34 s. This arithmetic includes failures. It does not isolate a mechanism.

**Proof.** Under the [matched timing rule](analysis/model-pairs.csv), five of 18 task and language comparisons favored the adapter, six were unresolved and seven lacked enough passes. Every speed call requires all three pairs confirmed, unanimous direction and a median slower/faster ratio above 1.10. The five were the queue in Blood, Rattle, Python and JavaScript and the interval problem in Python.

## Hand-written programs

**Proof.** Wattch Lab run `20261229-005223-44c-blood-rattle` passed [validation](preflight/worker-run.json) under experiment hash `66e795381961c9d7`. All 147,612 replies agreed with the independent C oracle. The [build receipt](preflight/workers.json) records the release flags and toolchains. CPython has no long controls. The short deterministic requests each contain 33,554,432 updates. Each queue trial contains 4,096 independent jobs processed by one worker. The completed short-work medians are from [three measurements per cell](analysis/worker-summary.csv).

| Worker | Backlog ms | Histogram ms | Jobs/s at 1 | Jobs/s at 32 | p95 ms at 1 | p95 ms at 32 |
|---|---:|---:|---:|---:|---:|---:|
| Blood | 50.13 | 32.59 | 56,467 | 78,936 | 0.0228 | 0.4519 |
| Rattle | 42.30 | 32.43 | 63,183 | 93,108 | 0.0194 | 0.3702 |
| Rust | 43.31 | 32.44 | 62,139 | 90,379 | 0.0197 | 0.3875 |
| C++20 | 49.75 | 32.32 | 55,941 | 81,271 | 0.0222 | 0.4423 |
| CPython | 5,209.53 | 3,340.23 | 740 | 771 | 2.0149 | 47.5095 |
| Node.js | 48.78 | 33.29 | 26,841 | 55,167 | 0.0432 | 1.1116 |

**Proof.** In [paired runs](analysis/worker-pairs.csv), Rattle took 15.6% less time than Blood on the single backlog and 17.2% less on the longer backlog. The queue time fell by 10.6% at one outstanding job and 15.2% at 32. Neither histogram cleared the decision rule. The percentages use one minus the median Rattle/Blood time ratio over three matched seeds. The [depth ratios](analysis/queue-ratios.csv) are within each worker. Throughput rose for all six, alongside greater p95 latency. One controller talks to one process over pipes. There is no network service or pool of 32 workers.

## Offline verification

**Proof.** From the repository root with Python 3.12, these commands recheck the published evidence without starting a model or executing a submission. The diff prints nothing.

```sh
python3.12 -B -m tools.six_languages out/six
diff -ru results/e44c/analysis out/six
```

**Unknown.** Performance on other models, quantizations, prompts, token budgets, language versions or machines. Test success on the finite cases cannot establish universal correctness. The earlier [Mac study](../e44b/analysis/REPORT.md) uses a different engine and judging path. Keep its elapsed times and host power estimates separate. I recorded no energy for the worker programs in this run and draw no energy comparison from it.
