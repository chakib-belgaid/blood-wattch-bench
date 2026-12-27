# E44 · Blood on Apple Silicon

All ranges are observed minima and maxima around the median. Each row represents three paired blocks. A pass means all 200 cases matched. The test suite cannot establish general correctness.

## Warm fixed work

| Case | Worker | Completion (ms) | Jobs/s | Queue p95 (ms) |
|---|---|---:|---:|---:|
| backlog | blood | 75.154 [74.666–77.348] | — | — |
| backlog | rust | 77.398 [69.215–78.817] | — | — |
| backlog | cpp | 80.418 [79.940–81.386] | — | — |
| backlog | python | 3,543.319 [3,462.601–3,641.573] | — | — |
| backlog | js | 70.685 [69.579–71.167] | — | — |
| bins | blood | 40.162 [39.173–41.090] | — | — |
| bins | rust | 39.949 [39.916–40.180] | — | — |
| bins | cpp | 41.147 [39.956–41.507] | — | — |
| bins | python | 2,629.258 [2,579.084–2,742.411] | — | — |
| bins | js | 41.070 [40.764–42.069] | — | — |
| queue1 | blood | 109.401 [107.308–110.715] | 37,440.243 [36,995.835–38,170.485] | 0.046 [0.044–0.047] |
| queue1 | rust | 111.441 [103.873–116.513] | 36,755.012 [35,154.812–39,432.801] | 0.053 [0.047–0.054] |
| queue1 | cpp | 127.477 [127.115–130.347] | 32,131.265 [31,423.775–32,222.706] | 0.060 [0.060–0.060] |
| queue1 | python | 3,521.620 [3,502.169–3,529.523] | 1,163.101 [1,160.497–1,169.561] | 1.491 [1.490–1.532] |
| queue1 | js | 114.919 [114.841–117.044] | 35,642.393 [34,995.312–35,666.588] | 0.052 [0.050–0.052] |
| queue32 | blood | 79.160 [78.212–80.045] | 51,743.522 [51,171.483–52,370.453] | 0.812 [0.765–0.854] |
| queue32 | rust | 81.848 [80.486–85.457] | 50,043.806 [47,930.374–50,891.075] | 1.009 [0.898–1.050] |
| queue32 | cpp | 89.374 [83.897–92.919] | 45,829.712 [44,081.523–48,821.527] | 0.969 [0.822–1.112] |
| queue32 | python | 3,460.137 [3,406.560–3,492.162] | 1,183.768 [1,172.912–1,202.386] | 30.946 [30.607–31.614] |
| queue32 | js | 74.517 [71.402–78.240] | 54,967.015 [52,351.738–57,365.273] | 0.811 [0.781–0.857] |
| long-backlog | blood | 1,913.987 [1,911.486–1,993.986] | — | — |
| long-backlog | rust | 1,964.755 [1,960.551–2,055.166] | — | — |
| long-backlog | cpp | 1,961.090 [1,956.846–1,961.248] | — | — |
| long-backlog | js | 5,099.437 [5,018.898–5,191.332] | — | — |
| long-bins | blood | 1,078.507 [1,078.211–1,082.483] | — | — |
| long-bins | rust | 1,076.566 [1,076.206–1,077.947] | — | — |
| long-bins | cpp | 1,077.304 [1,074.520–1,138.287] | — | — |
| long-bins | js | 1,179.472 [1,123.739–3,704.827] | — | — |

The two long controls omit CPython. Throughput and p95 include the shared broker and pipe. [Paired time ratios](paired.csv) use A divided by B. Call a direction only if all three pairs agree and the median slower/faster ratio exceeds 1.10.

## Changing the credit limit

| Worker | Throughput at 32 / 1 | p95 at 32 / 1 |
|---|---:|---:|
| blood | 1.399 [1.341–1.399] | 17.156 [16.606–19.295] |
| rust | 1.362 [1.215–1.448] | 19.132 [16.497–22.236] |
| cpp | 1.422 [1.403–1.519] | 16.218 [13.778–18.410] |
| python | 1.020 [1.003–1.034] | 20.529 [20.193–21.217] |
| js | 1.571 [1.469–1.608] | 15.567 [15.080–16.999] |

## Time to first accepted function

31/45 solved. Times to pass include failed attempts, compilation and testing. Conditional medians omit unsolved trials. Time spent and attempt counts include them.

| Task | Language | First try | By third | Time to pass (s) | Time spent (s) | Attempts total |
|---|---|---:|---:|---:|---:|---:|
| backlog | blood | 1/3 | 3/3 | 32.567 [11.497–33.026] | 32.567 [11.497–33.026] | 7 |
| backlog | rust | 3/3 | 3/3 | 10.007 [9.832–10.137] | 10.007 [9.832–10.137] | 3 |
| backlog | cpp | 3/3 | 3/3 | 8.771 [8.480–8.917] | 8.771 [8.480–8.917] | 3 |
| backlog | python | 3/3 | 3/3 | 25.242 [8.254–35.973] | 25.242 [8.254–35.973] | 3 |
| backlog | js | 3/3 | 3/3 | 7.666 [7.435–10.687] | 7.666 [7.435–10.687] | 3 |
| union | blood | 0/3 | 0/3 | — | 34.627 [34.564–39.869] | 9 |
| union | rust | 3/3 | 3/3 | 10.060 [9.847–10.258] | 10.060 [9.847–10.258] | 3 |
| union | cpp | 2/3 | 3/3 | 10.802 [10.472–33.941] | 10.802 [10.472–33.941] | 5 |
| union | python | 3/3 | 3/3 | 5.282 [5.142–5.554] | 5.282 [5.142–5.554] | 3 |
| union | js | 3/3 | 3/3 | 9.000 [8.090–9.035] | 9.000 [8.090–9.035] | 3 |
| retry | blood | 0/3 | 0/3 | — | 100.940 [80.692–102.006] | 9 |
| retry | rust | 0/3 | 0/3 | — | 97.554 [91.569–115.731] | 9 |
| retry | cpp | 0/3 | 0/3 | — | 125.656 [99.527–159.012] | 9 |
| retry | python | 1/3 | 2/3 | 49.224 [17.918–80.530] | 80.530 [17.918–119.145] | 6 |
| retry | js | 1/3 | 2/3 | 66.243 [32.962–99.524] | 99.524 [32.962–107.534] | 6 |

**Proposed decision.** Stop the five-way agent claim. Below two passes in three for union/blood, retry/blood, retry/rust, retry/cpp.

[Trial costs and verdicts](agent.csv) include prompt and output tokens as reported by llama.cpp. Cold compilation and fresh container setup are part of the task. The first request uses a warm model with prompt reuse disabled.

## Gross host estimates

CPU and GPU remain separate. Runtime slots include the unused tail at fixed work. Agent windows are variable-length attempts through the final verdict and cannot establish energy efficiency. No background subtraction. Missing values are excluded only from the affected metric. The CSV files include full-interval and outer-interval sensitivity estimates.

| Stage | Case | Language | CPU windows | CPU J | GPU J | CPU mJ/job |
|---|---|---|---:|---:|---:|---:|
| runtime | backlog | blood | 3/3 | 27.650 [25.840–28.007] | 99.650 [99.457–100.750] | — |
| runtime | backlog | rust | 3/3 | 28.009 [27.090–33.504] | 99.854 [99.462–101.022] | — |
| runtime | backlog | cpp | 3/3 | 26.830 [26.367–28.025] | 99.594 [99.582–100.557] | — |
| runtime | backlog | python | 3/3 | 50.994 [49.101–51.951] | 99.894 [99.679–100.926] | — |
| runtime | backlog | js | 3/3 | 26.411 [26.140–26.464] | 99.870 [99.707–100.730] | — |
| runtime | bins | blood | 3/3 | 27.657 [26.515–28.448] | 100.470 [99.594–100.598] | — |
| runtime | bins | rust | 3/3 | 26.205 [25.895–26.452] | 100.653 [99.731–100.784] | — |
| runtime | bins | cpp | 3/3 | 27.483 [26.204–27.964] | 100.487 [99.607–100.666] | — |
| runtime | bins | python | 3/3 | 43.640 [43.033–44.843] | 100.510 [99.887–100.961] | — |
| runtime | bins | js | 3/3 | 27.790 [27.135–28.631] | 100.291 [99.769–101.095] | — |
| runtime | queue1 | blood | 3/3 | 26.867 [26.785–27.827] | 100.580 [99.951–100.685] | 6.559 [6.539–6.794] |
| runtime | queue1 | rust | 3/3 | 26.975 [26.609–27.323] | 100.450 [99.625–100.597] | 6.586 [6.496–6.671] |
| runtime | queue1 | cpp | 3/3 | 26.634 [26.475–27.283] | 100.398 [99.666–100.473] | 6.502 [6.464–6.661] |
| runtime | queue1 | python | 3/3 | 49.712 [48.137–51.686] | 100.579 [99.997–100.768] | 12.137 [11.752–12.619] |
| runtime | queue1 | js | 3/3 | 28.161 [26.395–28.551] | 100.146 [99.818–100.481] | 6.875 [6.444–6.970] |
| runtime | queue32 | blood | 3/3 | 26.303 [26.254–26.306] | 100.291 [99.648–100.819] | 6.422 [6.410–6.422] |
| runtime | queue32 | rust | 3/3 | 26.546 [26.268–26.597] | 100.169 [99.628–100.622] | 6.481 [6.413–6.493] |
| runtime | queue32 | cpp | 3/3 | 28.218 [26.927–28.729] | 100.215 [99.647–100.679] | 6.889 [6.574–7.014] |
| runtime | queue32 | python | 3/3 | 50.722 [50.200–50.844] | 100.534 [100.022–100.978] | 12.383 [12.256–12.413] |
| runtime | queue32 | js | 3/3 | 26.447 [26.157–26.548] | 100.292 [99.988–100.942] | 6.457 [6.386–6.481] |
| runtime | long-backlog | blood | 3/3 | 55.143 [54.828–59.594] | 167.544 [166.443–168.274] | — |
| runtime | long-backlog | rust | 3/3 | 56.745 [56.179–56.752] | 167.513 [166.714–168.065] | — |
| runtime | long-backlog | cpp | 3/3 | 56.446 [55.432–56.603] | 166.943 [166.251–168.147] | — |
| runtime | long-backlog | js | 3/3 | 80.164 [79.572–81.752] | 167.911 [166.963–168.325] | — |
| runtime | long-bins | blood | 3/3 | 50.571 [49.838–52.267] | 167.305 [166.864–168.063] | — |
| runtime | long-bins | rust | 3/3 | 51.660 [50.036–52.360] | 167.600 [167.435–168.102] | — |
| runtime | long-bins | cpp | 3/3 | 50.240 [49.326–52.320] | 167.371 [166.656–168.160] | — |
| runtime | long-bins | js | 3/3 | 53.248 [52.413–73.097] | 167.223 [167.081–168.385] | — |
| agent | backlog | blood | 3/3 | 210.753 [77.957–216.196] | 575.146 [198.514–583.567] | — |
| agent | backlog | rust | 2/3 | 63.596 [60.529–66.664] | 172.189 [170.479–173.899] | — |
| agent | backlog | cpp | 3/3 | 57.703 [56.190–64.791] | 152.253 [147.069–152.918] | — |
| agent | backlog | python | 3/3 | 152.349 [49.877–208.711] | 430.064 [143.815–609.776] | — |
| agent | backlog | js | 3/3 | 48.516 [46.320–65.743] | 133.347 [128.936–184.278] | — |
| agent | union | blood | 3/3 | 213.059 [209.294–251.172] | 611.070 [608.734–697.637] | — |
| agent | union | rust | 3/3 | 61.112 [60.001–63.571] | 174.162 [169.505–176.900] | — |
| agent | union | cpp | 3/3 | 69.242 [68.460–218.332] | 185.884 [180.195–595.146] | — |
| agent | union | python | 3/3 | 32.733 [30.900–33.103] | 93.318 [90.871–98.028] | — |
| agent | union | js | 3/3 | 53.620 [48.315–56.176] | 154.169 [140.741–157.144] | — |
| agent | retry | blood | 3/3 | 595.321 [497.783–597.121] | 1,744.404 [1,405.800–1,763.365] | — |
| agent | retry | rust | 3/3 | 617.910 [548.104–678.439] | 1,690.587 [1,581.486–1,992.381] | — |
| agent | retry | cpp | 3/3 | 747.231 [598.062–966.673] | 2,161.746 [1,715.701–2,741.916] | — |
| agent | retry | python | 3/3 | 472.684 [105.704–782.456] | 1,372.579 [306.734–2,038.771] | — |
| agent | retry | js | 3/3 | 586.551 [198.086–649.438] | 1,703.197 [559.440–1,848.081] | — |

* runtime has 84 checked MCP windows. Energy counts are {'admitted': 84}. End CPU temperature in °C was 82.263 [79.692–84.840]. Pre-window CPU power in W was 4.377 [4.138–5.047].
* agent has 45 checked MCP windows. Energy counts are {'admitted': 44, 'cadence': 1}. End CPU temperature in °C was 84.639 [83.114–88.136]. Pre-window CPU power in W was 4.442 [4.251–6.778].

This is a single shared Mac. Background load, host power management, clock alignment and model familiarity can all affect these observations. No attribution to a process or to a language as a whole.
