# Obfuscated recovery with one versus ten property operations

Both runs used the same 35 repositories and 51,609 traceable source–bundle pairs. Each run used the same obfuscated code, ReCall implementation, recovery settings and embedding model digest, with the minimum number of property operations changed from ten to one for both sides of POG anchor matching.

| Metric | Minimum 10 | Minimum 1 |
|---|---:|---:|
| Initial POG candidates | 245 | 172,500 |
| Accepted pairs | 21,082 | 43,909 |
| Assessed predictions | 19,803 | 38,982 |
| Correct pairs | 19,758 | 38,569 |
| Simulated validation calls | 40,768 | 86,429 |
| Recovery | 38.28% | 74.73% |
| Assessed precision | 99.77% | 98.94% |

| Accepting stage | Accepted, min 10 | Correct, min 10 | Accepted, min 1 | Correct, min 1 | Incorrect assessed, min 1 | Unassessed, min 1 |
|---|---:|---:|---:|---:|---:|---:|
| POG | 222 | 186 | 6,106 | 3,267 | 267 | 2,572 |
| AST | 4,376 | 3,088 | 7,249 | 4,748 | 146 | 2,355 |
| Simulated validation | 16,484 | 16,484 | 30,554 | 30,554 | 0 | 0 |

Recovery increased in 34 repositories, was unchanged in 0, and decreased in 1.

Of the 5 repositories with zero initial POG candidates at minimum ten, 5 produced candidates at minimum one. The pipeline recovered 1,368 of their 2,948 assessed pairs.

Each accepted pair is counted once at the stage that accepted it. Correctness is measured only on labeled bundle targets. The validation stage uses real embedding rankings with an exact oracle for acceptance. These results apply to the default javascript-obfuscator 4.1.1 preset with seed 42.

To reproduce the treatment from this directory, run `python3 run-all.py`. Run `python3 summarize.py` to rebuild the comparison with the saved threshold-10 control.
