# How long did Qwen4 take to produce passing code?

The live controller accepted 31 of 45 trials. The 14 unsolved trials accounted for **21.8 of 31.6 minutes** inside the timed loop. The model was already loaded and GPU activity was high.

Both clocks start at the initial request and include prior failed attempts. Times are in seconds. Each median uses only successful trials, with no value for an unsolved group.

* **Response** ends when the earliest answer found to pass reaches the client. It is a retrospective measurement from saved text, before checking that answer.
* **Live pass** ends when the original controller accepts a submission. It includes sandbox startup, compilation and testing. First try and by third use the original verdicts.
* **Unsolved** is the total time spent in unsuccessful trials, with all attempts counted.

## Bounded backlog

| Language | First try | By third | Median response | Median live pass | Unsolved, total |
|---|---:|---:|---:|---:|---:|
| Blood | 1/3 | 3/3 | 9.28 | 32.57 | 0.00 |
| Rust | 3/3 | 3/3 | 9.43 | 10.01 | 0.00 |
| C++ | 3/3 | 3/3 | 7.69 | 8.77 | 0.00 |
| Python | 3/3 | 3/3 | 24.94 | 25.24 | 0.00 |
| JavaScript | 3/3 | 3/3 | 7.42 | 7.67 | 0.00 |

## Interval union

| Language | First try | By third | Median response | Median live pass | Unsolved, total |
|---|---:|---:|---:|---:|---:|
| Blood | 0/3 | 0/3 | — | — | 109.06 |
| Rust | 3/3 | 3/3 | 9.53 | 10.06 | 0.00 |
| C++ | 2/3 | 3/3 | 9.61 | 10.80 | 0.00 |
| Python | 3/3 | 3/3 | 5.09 | 5.28 | 0.00 |
| JavaScript | 3/3 | 3/3 | 8.59 | 9.00 | 0.00 |

## Retry scheduler

| Language | First try | By third | Median response | Median live pass | Unsolved, total |
|---|---:|---:|---:|---:|---:|
| Blood | 0/3 | 0/3 | — | — | 283.64 |
| Rust | 0/3 | 0/3 | — | — | 304.85 |
| C++ | 0/3 | 0/3 | — | — | 384.20 |
| Python | 1/3 | 2/3 | 48.90 | 49.22 | 119.15 |
| JavaScript | 1/3 | 2/3 | 65.81 | 66.24 | 107.53 |

## Why the Blood backlog numbers differ

The original parser discarded function signatures written on the same line as the opening Markdown fence. For two trials, the first answer passed 1,200 checks when extracted intact. In both, the live controller accepted a later answer after two retries. The remaining seven affected answers still failed to compile.

A corrected live controller could have sent different feedback or stopped sooner. There is no measured live time for that alternative.

[Recorded trials](analysis/agent.csv) · [Attempts](diagnostic/attempts.csv) · [Extraction audit](parser-audit.txt) · [Challenge checks](verification.txt)
