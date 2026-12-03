# Paired simulation on original and obfuscated JavaScript

The two arms share 35 repositories and 51,609 verified source–bundle pairs. Recovery is correct pairs divided by paired ground truth. Assessed precision is correct pairs divided by accepted predictions on labeled targets. The validation decisions use the ground-truth oracle.

| Minimum property operations | Bundle | Correct pairs | Assessed predictions | Recovery | Assessed precision |
|---:|---|---:|---:|---:|---:|
| 1 | Original | 48,047 | 48,480 | 93.10% | 99.11% |
| 1 | Obfuscated | 38,569 | 38,982 | 74.73% | 98.94% |
| 10 | Original | 46,361 | 46,496 | 89.83% | 99.71% |
| 10 | Obfuscated | 19,758 | 19,803 | 38.28% | 99.77% |
