# How long does it take to get working code in six languages?

[Results](../results/e44c/REPORT.md) · [All trials](../results/e44c/analysis/trials.csv) · [Worker times](../results/e44c/analysis/worker-summary.csv) · [Export ledger](../results/e44c/public-export.json)

I ran this on the night of December 28–29, 2026. It repeats the three problems from the [Mac experiment](exp44b.md) with Rattle and a fourth deployment added, and moves the compiling and testing to an Intel Linux desktop. The Mac results stay separate. I never compare times across the two setups.

## Replay on any machine with Python 3.12

```sh
python3.12 -B -m tools.six_languages out/six
diff -ru results/e44c/analysis out/six
```

The diff should print nothing. The replay needs no network, model weights, Docker or administrator access. It reads the model answers as data and never executes them. It checks the archive digests, the frozen method, the schedule, every prompt, the submitted source, the feedback, the clocks and the saved test outputs. It recomputes the expected answers for the extra cases with a second implementation, and checks all 147,612 worker replies against the archived answers of the [C reference](../tools/e44/workers/oracle.c).

## What ran

| Series | Work per seed | Trials over three seeds |
|---|---|---:|
| Fixed work | Backlog and histogram, six languages | 36 |
| Queue | One worker, 4,096 jobs, up to 1 or 32 outstanding, six languages | 36 |
| Longer fixed work | Both computations, every language except Python | 30 |
| Agent | Four deployments, three problems, six languages | 216 |

A 32 GB Apple M5 served one warm model at a time with llama.cpp b13721 and prompt caching off. An Intel Core i7-11700F ran the worker programs with networking off, and later compiled and tested the agent submissions in a fresh sandbox for each one.

- **Deployments.** Qwen4-35B-A3B, Muse Glimmer 1.5 30B, Inkling 2 Mini, and the same Inkling file with the community [Thinkingless adapter](https://huggingface.co/Ash-Eriga/Inkling-2-Mini-Thinkingless-GGUF/blob/aa4c6548d0b6da0ad8a0d250276aebd72308116c/README.md) at scale 1. The [roster](../tools/e44c/roster.toml) gives the order for each seed.
- **Budget.** Up to three attempts of 1,536 generated tokens, including any reasoning. An answer that hits the limit is not compiled.
- **Rattle.** Compiled with `--unproved`. The run asks for no proofs and gives no formal guarantee.
- **Pass.** All 200 outputs match. Each accepted function then faced 1,000 different inputs.

## Clocks and decision rule

Both agent clocks start on the Mac at the first request. **Receipt** ends when the passing answer arrives. **Verdict** ends when the Mac learns it passed, after the trip to the desktop, the sandbox, compilation and tests. Both include earlier attempts. An unsolved trial has a duration and no pass time.

I fixed the rule before scoring. A comparison needs all three pairs, the same direction in each, and a median ratio of slower to faster above 1.10. Agent comparisons also need a confirmed pass in every trial. Fewer than two passes in three for any model, problem and language keeps the agent results at case studies. That happened in 17 of 72 groups.

## What changed in the public copy

- **Reasoning text.** The model server's separate `reasoning_content` field is removed from 249 scored replies, 18 warmups and 9 control replies. Final answers, token counts, verdicts and clocks are unchanged. The [ledger](../results/e44c/public-export.json) lists each affected file with its original digest.
- **Machine identifiers.** The two records of the same Linux boot use the same SHA-256 digest in place of its ID. The worker validation receipt follows the updated record digest. The SSH destination in the judge is a placeholder. The ledger lists the original and public file digests. The [method receipt](../results/e44c/preflight/method.json) retains the original frozen hashes.
- **Two lab scripts.** The runner and the run checker belong to a private repository. The [method receipt](../results/e44c/preflight/method.json) keeps their digests and the ledger names them.
- **The original plan.** This page replaces the lab version, which points to a private notebook. Its digest is in the ledger too.
- **Model weights, binaries and server logs.**

The Mac traces in the archives contain CPU and GPU power estimates. The replay uses them to check the time boundaries of each capture. I report no energy from this run.

## Running it again

The [offline replay](#replay-on-any-machine-with-python-312) works from this repository alone. A new measurement needs its own environment records, lab queue, binaries, judge address and method digest. The acquisition code retains the original checks for the sealed lab environment. [The compiler build](../tools/e34-build/lab-build-rattle.sh), [the libraries](../tools/e44c/libraries.sh), [the sandbox](../tools/e44c/oci.py) and [the controls](../tools/e44c/controls.py) show how it worked. Keep model submissions inside a disposable, isolated judge.
