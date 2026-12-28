# Can the agent accept the first passing answer?

[Full table](../results/e44b/analysis/REPORT.md) · [Parser comparison](../results/e44b/parser-check.md) · [Cost of retries](../results/e44b/retries.md) · [Original experiment](exp44-method.md)

I repeated the agent experiment on December 27–28, 2026 after fixing the code-block parser. The earlier 45 Qwen4 trials tell us what the first controller did. The new 135 trials use the corrected controller. I kept the two sets separate. The 84 hand-written worker measurements did not use this parser and were not repeated.

## Replay on any machine with Python 3.12

From the repository root, give the replay a fresh directory.

```sh
python3.12 -B scripts/replay.py out/replay
```

This verifies both rounds, regenerates the comparisons and fails if a report differs. It reads untrusted model outputs as data. It requires no network, weights, third-party packages, Docker, sensor or administrator access. The original reports land in `out/replay/analysis` and the new reports in `out/replay/e44b/analysis`.

To inspect just the second round and the two post-hoc calculations, use a separate empty destination.

```sh
mkdir -p out/check
python3.12 -B -m tools.e44b.replay results/e44b/evidence out/check/analysis --archive
diff -ru results/e44b/analysis out/check/analysis
python3.12 -B scripts/check-44b-extraction.py | diff -u results/e44b/parser-check.md -
python3.12 -B scripts/retries.py | diff -u results/e44b/retries.md -
```

Each diff should print nothing. The [archive reader](../scripts/e44_evidence.py) checks member names, types, sizes and SHA-256 digests. The [second replay](../tools/e44b/replay.py) checks the frozen method, deployment, schedule, prompts, submitted source, feedback, termination, timing, capture IDs, sensor records and saved test outputs. It recomputes expected answers with a second implementation for the additional cases. Replay checks the recorded outputs without executing generated code or drawing new samples.

## What changed

Qwen4 sometimes started the function immediately after the opening Markdown backticks. The [original parser](../tools/e44/grader.py) discarded the rest of that line. The [new parser](../tools/e44b/source.py) keeps source there. It strips a blank header, a recognized language tag or the specific redundant `priv` tag followed by a full `priv fn` declaration. It rejects ambiguous multiple fences, missing fences on one side, NULs, empty answers and oversized source. It never writes a missing signature.

[Regression tests](../tests/test_e44b_source.py) run the extractor over all 81 earlier attempts. Exactly nine extractions changed. The [pilot audit](../results/e44/parser-audit.txt) found two of the nine passed when regraded. For the Blood backlog, the [comparison script](../scripts/check-44b-extraction.py) checks the first request and final answer text against the corresponding first attempt in the new run. It also checks the actual new submission against the previously accepted bytes. The two nights had different background activity. The number of retries changed, but subtracting the two elapsed times cannot isolate the effect of this code change.

## An interval failure after the fix

The compiler received a complete function in the first Blood interval trial for seed 4401. Qwen4’s function already declared `t` as a `u64`. Qwen4 first wrote `covered[t as usize]`. The diagnostic suggested `.to_u64()`. The next answer used `covered[t.to_u64()]` and the compiler reported that `u64` had no such method. On the third try the submitted source was byte-for-byte identical to the first. All three builds failed. Glimmer used `seen[t] = 1` and passed on the first attempt.

The [attempts](../results/e44b/analysis/attempts.csv) contain a source digest for each submission. To read the actual function and feedback for these two trials without executing them, run this from the repository root.

```sh
for model in qwen4 glimmer; do
  tar -xOf "results/e44b/evidence/4401-$model/agent.tar.gz" "agent/cells/4401-$model-union-blood.json" | python3.12 -m json.tool
done
```

## What stayed fixed

The [configuration](../tools/e44b/experiment.toml), [method digest](../results/e44b/preflight/method.json), [machine](../results/e44b/preflight/host.json) and [unscored controls](../results/e44b/preflight/controls.json) record the setup. I used one 32 GB Apple M5, macOS 27.3.1, Python 3.12.16 and llama.cpp build b13368-7b923e60a. I served one warm UD-Q3_K_XL GGUF deployment at a time with an 8,192-token context and no prompt cache.

| Deployment | Template setting | Position in seeds 4401, 4402, 4403 |
|---|---|---|
| Qwen4-35B-A3B | Thinking disabled, effort off | 1, 3, 2 |
| Muse Glimmer 1.5 30B | Effort low | 2, 1, 3 |
| Inkling 2 Mini | Effort none | 3, 2, 1 |

Every deployment received the same 15 [task and language combinations](../tools/e44/tasks.py) per seed in the same order within that seed. Each prompt included a function signature, a syntax example and four public tests. I reused the [sampling settings](../tools/e44/agent.toml) and added 10,000 to the seed on each retry. All generated tokens count against 1,536 per attempt. Templates, tokenizers and reasoning behavior differ. Even the `none` setting did not guarantee all tokens would be available for the final answer.

A trial allowed up to three attempts with compiler or test feedback. A token limit consumes an attempt. A generation timeout of 180 seconds ends the trial. A fresh, networkless [Linux container](../tools/e44/judge) with a 45-second bound compiled or ran each submitted function. All 200 outputs had to match. I checked every accepted submission against another 1,000 disjoint inputs using [separate reference implementations](../scripts/verify-44-blood.py). Passing these cases is a finite test of behavior.

## Clocks and decision rules

Both clocks begin at the initial request. **Receipt** ends when the reply containing the accepted function arrives. **Verdict** ends after testing it. Both include previous attempts. The final sandbox, build and test are inside the verdict time. Loading weights, warmups, cooldowns and independent verification are outside both clocks. For an unsolved trial `spent_s` remains populated and both pass times are blank.

I compared two deployments only on the same task and language when both passed and were confirmed on all three seeds. All three differences had to agree in direction and the median ratio of slower to faster had to exceed 1.10. Of [45 matched comparisons](../results/e44b/analysis/paired.csv), 22 met the rule, six were unresolved and 17 lacked complete coverage. Nine of 45 model, task and language combinations missed the separate threshold of two passes in three for a broader study.

[Wattch MCP](../tools/e44/meter.py) captured each trial. The [measurement procedure](exp44-method.md#measurement-windows) keeps CPU and GPU estimates separate. Of 135 windows, 11 failed the sensor linkage check and six failed the cadence check. Their times and verdicts still count. The other 118 describe the shared host. I draw no energy ranking from them.

## Public evidence and live replication

The [archives](../results/e44b/evidence) include requests, final replies including empty answers, exact submissions, verdicts, token counts, clocks, traces and independent test records. One generation timed out without a reply. The public export omits the model server’s separate `reasoning_content` field from 124 scored replies and 12 warmups. The [export ledger](../results/e44b/public-export.json) records the affected members, original file digests and omitted field counts. The adjacent archive manifests describe the published bytes. The released reports match those computed before export. Only final text was submitted or fed back to the model. Weights, binaries, server logs and private reasoning are excluded.

The [acquisition code](../tools/e44b/run.py) records the actual lab run. Its admission checks require the original local queue, Mac, binary digests and judge image. A fresh clone supports offline evidence replay. An independent hardware replication would need its own environment records, schedule and method digest. The [pilot setup](exp44-method.md) describes the workers, meter and sandbox. Keep any live model submission inside a disposable isolated judge.
