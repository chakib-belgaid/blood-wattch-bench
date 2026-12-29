# Raw six-language recordings

[Results](../REPORT.md) · [Trial table](../analysis/trials.csv) · [Attempt table](../analysis/attempts.csv) · [Worker table](../analysis/runtime.csv) · [Method](../../../experiments/exp44c.md) · [Privacy edits](../public-export.json)

The recordings cover 216 coding trials and 102 hand-written worker trials. All paths in the examples start at the repository root. Python 3.12 and its standard library are enough. These examples read recorded data without running any generated code.

## Follow one retry

Find `4401-qwen4-union-rattle` in [attempts.csv](../analysis/attempts.csv). The ID gives the seed, model, task and language. The first Rattle answer failed to compile. Qwen4 received the diagnostic and its next answer passed.

The [agent archive](agents/4401-qwen4/agent.tar.gz) holds the two requests, final replies, judge records and client timestamps. The [verification archive](agents/4401-qwen4/verification.tar.gz) holds the independent check of the passing function. The following commands verify the [agent](agents/4401-qwen4/agent.sha256.json) and [verification](agents/4401-qwen4/verification.sha256.json) file digests while unpacking them into a fresh directory.

```sh
python3.12 -B scripts/e44_evidence.py unpack results/e44c/evidence/agents/4401-qwen4 out/example --stage agent
python3.12 -B scripts/e44_evidence.py unpack results/e44c/evidence/agents/4401-qwen4 out/example --stage verification
```

```python
import json
from pathlib import Path

trial = "4401-qwen4-union-rattle.json"
cell = json.loads((Path("out/example/agent/cells") / trial).read_bytes())
for attempt in cell["attempts"]:
    elapsed = (attempt["end"] - cell["start"]) / 1e9
    print(attempt["judge"]["verdict"], round(elapsed, 3))
check = json.loads((Path("out/example/verification") / trial).read_bytes())
print(check["count"], "extra cases")
```

Expected output

```text
compile 7.396
pass 15.096
1000 extra cases
```

Both times start at the first request. The passing reply arrived at 14.762 seconds. The client learned that it passed at 15.096 seconds. The extra 1,000 cases ran after the timed trial.

## Read the archives

The [12 blocks](agents/) cover four deployments and three seeds. Each contains 18 trials across six languages and three tasks. All 349 attempts, including failed attempts, appear in the cell records. An unsuccessful trial has no independent pass record.

| Location in a block | Contents |
| --- | --- |
| `agent/cells/<id>.json` | Ordered attempts, request messages, final reply, token counts, verdicts and monotonic timestamps in nanoseconds |
| `agent/runs/<id>/` | Wattch MCP metadata, source descriptions, raw trace and event trace for one timed trial |
| `agent/schedule.json`, `agent/server.json`, `agent/warm.json` | Execution order, deployment settings and warmup requests |
| `verification/<id>.json` | Independent judge output for each of the 161 accepted functions |

The [tasks and initial cases](../../../tools/e44/tasks.py), [six-language prompts](../../../tools/e44c/workload.py) and [independent case generator](../../../scripts/verify-44-blood.py) let the [replay](../../../tools/six_languages.py) reconstruct the checks. The saved code is untrusted text.

## Inspect worker timings

[workers.json.gz](workers.json.gz) contains the raw worker outputs and timing rows for the fixed computations and FIFO queues. The [build record](../preflight/workers.json), [trial plan](../preflight/method.json) and [worker validation](../preflight/workers-validated.json) identify the run. The [broker](../../../tools/e44/runtime.py) stores each row as job ID, admission time, reply time and returned value. Both times are nanoseconds since the start of the batch.

```python
import gzip
import json

with gzip.open("results/e44c/evidence/workers.json.gz", "rt") as source:
    recording = json.load(source)
batch = next(c for c in recording["cells"] if c["id"] == "4401-queue32-blood")
job, start, end, value = batch["rows"][0]
assert value == recording["reference"]["4401-queue32"][job]
print(len(batch["rows"]), "jobs")
print((end - start) / 1e6, "ms for the first job")
```

The example reads 4,096 jobs. The first job took 0.40302 ms from admission to receipt. The [worker audit](../../../tools/e44c/worker_audit.py) checks all 147,612 replies against the independently archived [C reference](../../../tools/e44/workers/oracle.c) answers. The [full replay](../../../README.md#replay-the-experiments) includes instructions for rebuilding that reference.

## Scope of the export

The [ledger](../public-export.json) records the omission of private reasoning fields and the edits to machine identifiers. It preserves the original digests. The measured reply content, timings, token counts and test outputs are unchanged. The Mac traces support timing checks. This run measures no worker energy. Model weights, executables, server logs and private lab infrastructure are outside this export.
