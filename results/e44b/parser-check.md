# Did the original Blood signature reach the judge?

Post-hoc audit of the Qwen4 bounded backlog. All three first requests and first reply texts matched across nights. Each newly submitted function matched the bytes eventually accepted in the pilot. Times are seconds from the first request.

| Seed | Bytes | Pilot dropped line | Pilot attempts | New attempts | Pilot verdict | New receipt | New verdict |
|---|---:|---|---:|---:|---:|---:|---:|
| 4401 | 416 | yes | 3 | 1 | 33.026 | 6.752 | 9.415 |
| 4402 | 416 | yes | 3 | 1 | 32.567 | 5.646 | 7.260 |
| 4403 | 416 | no | 1 | 1 | 11.497 | 5.731 | 7.556 |

Median time to acceptance was 32.567 s in the pilot. In the new run the median receipt time was 5.731 s and the median acceptance time was 7.556 s. The two lost signatures explain the extra retries. Machine load and generation times also changed, so the timing difference alone cannot isolate the parser's effect.

## Inkling 2 Mini on the retry scheduler

45 of 45 attempts hit the generation limit with empty final text. Those attempts supplied no function to the compiler. This describes the tested token budget and template.
