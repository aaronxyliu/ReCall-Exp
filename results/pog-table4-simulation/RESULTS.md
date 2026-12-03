# POG size sensitivity on the Table 4 cohort

35 repositories, 58,128 ground-truth pairs and 282 repository–library instances. Each threshold is an inclusive minimum on own-body property operations for both endpoints. Each run rebuilds POG anchors, reruns source-first graph exploration, AST matching and top-three embedding ranking to a fixed point, and enforces one-to-one admission. The archived inventories, graphs and recovery settings are shared. Threshold 10 reproduces every archived final promotion, including its stage, in each repository.

For validation we reused the recorded verdict for the same source and bundle IDs, preferring the final rechecked trace. For a previously unseen pair, the simulation accepts exact ground-truth matches and rejects incorrect and unassessed pairs. Model precision and downstream outcomes therefore depend on this substitution. Archived decisions include the original ground-truth-guided rechecks. Missing embedding vectors use the locally served Qwen embedding model with the archived model digest.

Initial anchor share counts all admitted anchors divided by ground-truth pairs. Precision excludes unassessed outputs. Recovery counts correctly recovered targets divided by all ground-truth pairs. Percentages aggregate raw counts across repositories.

Time is a workload projection on the original Table 4 hardware. Within each repository we hold baseline non-chat time fixed and scale queue-adjusted chat service time by the ratio of distinct validation pairs to the threshold-10 control. This assumes similar average request duration, prompt recheck overhead and caching across thresholds. The single repository with zero baseline requests also made zero requests at thresholds 1–3. Graph and AST work can also vary. Per-library time divides the projected total by the Table 4 library count. Measured local recovery-loop wall times are available in the repository JSON files and include cache effects and concurrent execution.

## Threshold 1

| Group | Initial anchor % | POG precision % | AST precision % | Model precision % | Overall precision % | Recovery % | Projected h:mm:ss | Min/library | Oracle calls / validation calls |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Webpack | 72.37 | 98.74 | 98.14 | 96.55 | 98.39 | 92.73 | 03:06:16 | 2.48 | 1,501 / 6,908 |
| Vite | 53.13 | 98.67 | 98.80 | 97.81 | 98.63 | 88.85 | 03:18:40 | 2.51 | 3,973 / 8,209 |
| esbuild | 69.14 | 99.52 | 99.85 | 98.46 | 99.57 | 96.75 | 00:19:08 | 0.47 | 187 / 629 |
| Rollup | 65.25 | 99.85 | 99.20 | 100.00 | 99.62 | 98.78 | 00:02:00 | 0.22 | 44 / 97 |
| Turbopack | 74.54 | 98.75 | 98.08 | 98.78 | 98.56 | 85.65 | 03:54:37 | 3.91 | 3,407 / 10,701 |
| Parcel | 26.63 | 98.38 | 98.54 | 96.88 | 97.51 | 83.06 | 01:22:20 | 9.15 | 376 / 4,401 |
| Bun | 60.01 | 99.80 | 99.84 | 97.01 | 99.70 | 98.46 | 00:06:13 | 0.69 | 57 / 174 |
| Overall | 63.15 | 98.86 | 98.60 | 97.57 | 98.63 | 90.53 | 12:09:13 | 2.59 | 9,545 / 31,119 |

## Threshold 2

| Group | Initial anchor % | POG precision % | AST precision % | Model precision % | Overall precision % | Recovery % | Projected h:mm:ss | Min/library | Oracle calls / validation calls |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Webpack | 62.60 | 99.35 | 98.37 | 96.68 | 98.76 | 93.42 | 03:11:17 | 2.55 | 1,244 / 7,158 |
| Vite | 44.38 | 99.51 | 98.12 | 90.86 | 97.88 | 89.71 | 03:26:53 | 2.62 | 3,359 / 8,894 |
| esbuild | 60.66 | 99.87 | 99.83 | 98.70 | 99.80 | 97.16 | 00:20:18 | 0.50 | 170 / 677 |
| Rollup | 56.50 | 100.00 | 99.35 | 100.00 | 99.72 | 99.06 | 00:01:54 | 0.21 | 33 / 90 |
| Turbopack | 64.00 | 99.56 | 98.36 | 98.56 | 98.93 | 86.33 | 03:54:33 | 3.91 | 3,120 / 10,916 |
| Parcel | 20.66 | 99.30 | 99.68 | 97.08 | 97.94 | 82.71 | 01:26:26 | 9.60 | 371 / 4,630 |
| Bun | 51.66 | 99.88 | 99.86 | 97.67 | 99.76 | 99.17 | 00:06:57 | 0.77 | 51 / 211 |
| Overall | 53.97 | 99.52 | 98.49 | 95.41 | 98.60 | 91.19 | 12:28:18 | 2.65 | 8,348 / 32,576 |

## Threshold 3

| Group | Initial anchor % | POG precision % | AST precision % | Model precision % | Overall precision % | Recovery % | Projected h:mm:ss | Min/library | Oracle calls / validation calls |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Webpack | 50.49 | 99.45 | 98.65 | 96.79 | 98.86 | 93.22 | 03:22:20 | 2.70 | 1,198 / 7,727 |
| Vite | 34.15 | 99.67 | 98.44 | 91.33 | 97.94 | 89.61 | 03:30:29 | 2.66 | 3,149 / 9,241 |
| esbuild | 49.04 | 100.00 | 99.91 | 98.76 | 99.88 | 95.91 | 00:23:31 | 0.57 | 144 / 829 |
| Rollup | 43.97 | 100.00 | 99.66 | 100.00 | 99.81 | 99.25 | 00:01:53 | 0.21 | 28 / 93 |
| Turbopack | 50.45 | 99.85 | 98.92 | 98.65 | 99.20 | 83.74 | 03:50:31 | 3.84 | 2,455 / 10,748 |
| Parcel | 14.83 | 99.76 | 99.71 | 97.22 | 98.01 | 82.22 | 01:30:09 | 10.02 | 342 / 4,842 |
| Bun | 43.19 | 99.86 | 99.88 | 98.23 | 99.76 | 99.05 | 00:08:37 | 0.96 | 73 / 281 |
| Overall | 42.74 | 99.67 | 98.79 | 95.62 | 98.70 | 90.57 | 12:47:28 | 2.72 | 7,389 / 33,761 |

## Threshold 10

| Group | Initial anchor % | POG precision % | AST precision % | Model precision % | Overall precision % | Recovery % | Projected h:mm:ss | Min/library | Oracle calls / validation calls |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Webpack | 16.31 | 99.85 | 99.29 | 96.21 | 99.06 | 90.40 | 04:12:33 | 3.37 | 0 / 10,084 |
| Vite | 9.70 | 99.78 | 98.72 | 93.50 | 97.83 | 85.57 | 03:53:52 | 2.96 | 0 / 9,637 |
| esbuild | 16.95 | 100.00 | 100.00 | 99.16 | 99.85 | 90.96 | 00:38:15 | 0.93 | 0 / 1,464 |
| Rollup | 15.44 | 100.00 | 99.77 | 100.00 | 99.81 | 96.42 | 00:02:03 | 0.23 | 0 / 114 |
| Turbopack | 14.96 | 100.00 | 99.23 | 98.48 | 99.14 | 72.47 | 04:02:32 | 4.04 | 0 / 11,365 |
| Parcel | 2.47 | 100.00 | 99.72 | 96.78 | 97.36 | 75.45 | 01:37:23 | 10.82 | 0 / 5,971 |
| Bun | 15.46 | 99.61 | 100.00 | 99.06 | 99.82 | 99.11 | 00:11:14 | 1.25 | 0 / 387 |
| Overall | 13.21 | 99.86 | 99.19 | 96.08 | 98.69 | 85.79 | 14:37:53 | 3.11 | 0 / 39,022 |

## Reproduction

From the ReCall Exp directory, with the frozen RQ1 archives and local Ollama embedding model available:

```sh
jq -r '.subjects[].subject' RQ1/manifest.json | xargs -n 1 node scripts/rq1/simulate-pog-table4.mjs
python3 scripts/rq1/summarize-pog-table4.py
```
