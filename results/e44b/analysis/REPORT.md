# E44b · Corrected live coding-agent results

Method `47905123f6188e27d09e4e0ad0e0dc7943e0d5c9e31784e74d6b6a7b88a8063f`. All 135 trial histories and Wattch captures replayed. 105 accepted submissions passed 1,000 additional cases apiece. Proposal — stop at case studies. 9 groups fell below two passes in three.

## Including failed trials

| Deployment | First try | By third | Confirmed | Attempts | Failed seconds | All seconds | Admitted energy windows |
|---|---:|---:|---:|---:|---:|---:|---:|
| qwen4 | 28/45 | 31/45 | 31 | 77 | 938.62 | 1352.20 | 37/45 |
| glimmer | 44/45 | 44/45 | 44 | 46 | 244.12 | 2895.87 | 37/45 |
| inkling | 27/45 | 30/45 | 30 | 79 | 4777.32 | 6807.58 | 44/45 |

## Time to a passing function

Median seconds [minimum–maximum] among successful trials only. Both clocks start at the initial request and include prior failures. Receipt ends before testing the passing response. The verdict includes the final sandbox, build and test. A dash means no accepted answer.

| Task | Language | Model | First | Passed | Receipt | Verdict | Failed seconds |
|---|---|---|---:|---:|---:|---:|---:|
| backlog | blood | qwen4 | 3/3 | 3/3 | 5.731 [5.646–6.752] | 7.556 [7.260–9.415] | 0.00 |
| backlog | blood | glimmer | 3/3 | 3/3 | 56.778 [39.511–67.209] | 60.221 [41.044–68.843] | 0.00 |
| backlog | blood | inkling | 2/3 | 3/3 | 93.428 [91.759–170.037] | 95.139 [93.660–173.158] | 0.00 |
| backlog | rust | qwen4 | 3/3 | 3/3 | 5.793 [5.763–6.786] | 6.225 [6.159–7.173] | 0.00 |
| backlog | rust | glimmer | 3/3 | 3/3 | 46.070 [44.143–67.634] | 46.416 [44.514–68.110] | 0.00 |
| backlog | rust | inkling | 3/3 | 3/3 | 79.993 [39.762–82.486] | 80.411 [40.134–82.910] | 0.00 |
| backlog | cpp | qwen4 | 3/3 | 3/3 | 4.746 [4.592–5.472] | 5.503 [5.500–6.394] | 0.00 |
| backlog | cpp | glimmer | 3/3 | 3/3 | 43.988 [38.999–71.510] | 44.793 [39.733–72.591] | 0.00 |
| backlog | cpp | inkling | 3/3 | 3/3 | 57.685 [43.373–77.742] | 58.507 [44.102–79.731] | 0.00 |
| backlog | python | qwen4 | 3/3 | 3/3 | 19.972 [4.929–21.319] | 20.208 [5.069–22.685] | 0.00 |
| backlog | python | glimmer | 3/3 | 3/3 | 39.244 [34.776–49.814] | 39.381 [34.926–50.025] | 0.00 |
| backlog | python | inkling | 3/3 | 3/3 | 52.486 [51.302–59.874] | 52.626 [51.436–60.008] | 0.00 |
| backlog | js | qwen4 | 3/3 | 3/3 | 4.555 [4.382–7.266] | 4.754 [4.642–7.583] | 0.00 |
| backlog | js | glimmer | 3/3 | 3/3 | 37.043 [34.400–48.613] | 37.238 [34.587–49.134] | 0.00 |
| backlog | js | inkling | 3/3 | 3/3 | 50.224 [45.132–51.100] | 50.478 [45.395–51.307] | 0.00 |
| union | blood | qwen4 | 0/3 | 0/3 | — | — | 77.21 |
| union | blood | glimmer | 3/3 | 3/3 | 62.208 [40.309–71.020] | 63.783 [41.887–73.409] | 0.00 |
| union | blood | inkling | 1/3 | 3/3 | 147.619 [70.267–257.681] | 149.308 [71.898–259.345] | 0.00 |
| union | rust | qwen4 | 3/3 | 3/3 | 5.902 [5.689–17.413] | 6.279 [6.073–19.395] | 0.00 |
| union | rust | glimmer | 3/3 | 3/3 | 35.510 [34.054–56.410] | 35.835 [34.372–57.002] | 0.00 |
| union | rust | inkling | 3/3 | 3/3 | 51.572 [40.959–60.064] | 51.916 [41.337–60.422] | 0.00 |
| union | cpp | qwen4 | 2/3 | 3/3 | 5.920 [5.653–26.262] | 6.731 [6.385–27.692] | 0.00 |
| union | cpp | glimmer | 3/3 | 3/3 | 36.735 [34.276–43.595] | 37.466 [35.000–44.954] | 0.00 |
| union | cpp | inkling | 3/3 | 3/3 | 50.438 [35.653–51.404] | 51.189 [36.438–52.134] | 0.00 |
| union | python | qwen4 | 3/3 | 3/3 | 3.375 [3.059–4.668] | 3.503 [3.216–5.336] | 0.00 |
| union | python | glimmer | 3/3 | 3/3 | 31.846 [27.445–33.725] | 31.984 [27.591–34.052] | 0.00 |
| union | python | inkling | 3/3 | 3/3 | 34.612 [20.989–41.634] | 34.790 [21.133–41.775] | 0.00 |
| union | js | qwen4 | 3/3 | 3/3 | 5.314 [4.803–7.125] | 5.593 [5.023–7.577] | 0.00 |
| union | js | glimmer | 3/3 | 3/3 | 37.074 [32.960–44.378] | 37.275 [33.160–44.836] | 0.00 |
| union | js | inkling | 3/3 | 3/3 | 31.652 [26.188–41.102] | 31.865 [26.387–41.326] | 0.00 |
| retry | blood | qwen4 | 0/3 | 0/3 | — | — | 199.96 |
| retry | blood | glimmer | 3/3 | 3/3 | 109.968 [97.590–145.843] | 111.523 [99.171–151.836] | 0.00 |
| retry | blood | inkling | 0/3 | 0/3 | — | — | 993.17 |
| retry | rust | qwen4 | 0/3 | 0/3 | — | — | 204.01 |
| retry | rust | glimmer | 3/3 | 3/3 | 75.009 [71.456–132.222] | 75.373 [71.824–133.852] | 0.00 |
| retry | rust | inkling | 0/3 | 0/3 | — | — | 899.11 |
| retry | cpp | qwen4 | 0/3 | 0/3 | — | — | 313.57 |
| retry | cpp | glimmer | 3/3 | 3/3 | 96.706 [73.061–99.274] | 97.473 [73.857–100.604] | 0.00 |
| retry | cpp | inkling | 0/3 | 0/3 | — | — | 917.53 |
| retry | python | qwen4 | 1/3 | 2/3 | 33.631 [18.948–48.314] | 34.893 [21.179–48.608] | 76.72 |
| retry | python | glimmer | 2/3 | 2/3 | 61.554 [56.877–66.230] | 61.792 [57.008–66.577] | 244.12 |
| retry | python | inkling | 0/3 | 0/3 | — | — | 1015.05 |
| retry | js | qwen4 | 1/3 | 2/3 | 56.665 [19.458–93.872] | 57.433 [19.775–95.090] | 67.15 |
| retry | js | glimmer | 3/3 | 3/3 | 77.422 [72.754–97.481] | 77.634 [72.949–97.906] | 0.00 |
| retry | js | inkling | 0/3 | 0/3 | — | — | 952.46 |

## Boundaries

The [paired comparisons](paired.csv) use verdict times only for six passes across the matched triples. All three differences must agree and the median ratio must exceed 1.10. No comparison across different problems or nights is a speedup estimate.

The [trial data](trials.csv) include separate host CPU and GPU estimates in joules with interval sensitivities, temperature and activity. Rejected windows leave missing values. Generation duration includes all output tokens, including any reasoning. The [attempts](attempts.csv) retain failures and timing. [Cell summaries](cells.csv) include energy from all admitted trials including failures.

These are repeated prompts on one shared Mac. Different models, quantization details, tokenizers and reasoning modes limit attribution. A pass establishes agreement on the tested inputs. The server track stays stopped.
