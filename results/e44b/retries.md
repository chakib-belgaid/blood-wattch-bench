# What did retries buy?

Across 135 trials, 67 retries took 72.64 minutes and added 6 passes. Dividing the total retry time by those extra passes gives 12 minutes and 6 seconds per additional pass.

| Attempt | Tries | Passes added | Minutes |
|---|---:|---:|---:|
| 1 | 135 | 99 | 111.62 |
| 2 | 36 | 4 | 39.63 |
| 3 | 31 | 2 | 33.01 |

| Model | Retries | Passes added | Retry minutes |
|---|---:|---:|---:|
| Qwen4 | 32 | 3 | 11.60 |
| Muse Glimmer 1.5 | 1 | 0 | 3.00 |
| Inkling 2 Mini | 34 | 3 | 58.04 |

## Trials that passed after a failed attempt

| Trial | Outcomes in order | Total seconds |
|---|---|---:|
| 4401-inkling-backlog-blood | length/pass | 173.16 |
| 4401-inkling-union-blood | length/length/pass | 259.34 |
| 4401-qwen4-retry-js | format/pass | 95.09 |
| 4401-qwen4-union-cpp | hidden/hidden/pass | 27.69 |
| 4402-inkling-union-blood | length/pass | 149.31 |
| 4402-qwen4-retry-python | public/pass | 48.61 |

## After an empty answer

In 17 Inkling trials, at least one attempt used the full budget and returned empty final text. The 32 attempts after the first such reply in each trial took 55 minutes and 32 seconds and added 2 passes.

| Task | Affected trials | Later attempts | Later passes | Later seconds |
|---|---:|---:|---:|---:|
| backlog | 1 | 1 | 1 | 76.80 |
| union | 1 | 1 | 1 | 64.69 |
| retry | 15 | 30 | 0 | 3190.67 |

I checked final text in the [recordings](evidence) because a length stop can leave a partial answer. I counted from the verdict on the first empty length stop to the end of each trial. The two later passes were both in Blood, on the queue and interval problems for seed 4401. These durations are included in retry time above. I did not test a different stopping rule.

## Two ways of counting the same time

Trials ending without a pass took 99.33 of 184.26 minutes (53.9%). That includes their first attempts. Retry time counts the second and third attempts in both successful and unsuccessful trials. The two totals overlap.

I used [attempt times](analysis/attempts.csv) from the previous verdict, or from the first request for attempt one. Each [trial](analysis/trials.csv) ends at the final verdict or timeout. Model loading, warmups and the later independent checks are outside these times.

This is a post-hoc sum over repeated prompts on one host. It cannot predict how long the next retry will take or whether switching models would help.
