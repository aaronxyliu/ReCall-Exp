# End-to-end leave-one-out replay on the RQ4 datasets

These are **offline ablations with incomplete caches**. Only the all-edge controls are exact reproductions of completed Qwen3.8-27B runs. No inference service is called. The script refuses network model calls. Ground-truth labels are used for scoring after the matching runs only. No source maps are loaded for matching.

## What was rerun

The experiment covers Terser, javascript-obfuscator, and JS-Confuser on 35 repositories each. The original inputs, source and bundle graphs, original POG anchors and settings come from the RQ4 Qwen archives. The frozen RQ1 runtime starts each run from the anchors. It recomputes the candidate pools, normalized AST matches, edge-kind and direction checks, top-3 cosine ranking, early stopping, one-to-one allocation, delayed semantic promotions and subsequent rounds until convergence. Each omission filters both graphs before expansion. No full-run promotions are used to seed an ablation. The full arm must reproduce the entire ordered sequence of accepted source ID, bundle ID, stage and round in the corresponding archive.

The field arm names the **removed** group. full keeps all edges. sibling removes source-order proximity, contains removes lexical containment, call removes call edges, and other removes argument-reference, callee-callback and binding-reference. The additional semantic arm removes Call and Other jointly. The previous static-only scores are separate.

## Two explicit cache-miss policies

- cache reuses exact archived Qwen decisions. A prompt without a recorded response cannot promote a match. The loop tries the next ranked candidate within the top-3 budget. This may lose valid matches and suppress erroneous ones. It is not a lower bound on recovery or precision.
- proxy reruns each omission with the same exact hits. On a missing verdict it uses a regularized logistic regression on the RQ3 code similarity features, trained on archived Qwen decisions from other repositories in the same condition. No ground-truth labels enter training. Five folds are assigned by sorted repository name. All occurrences of a prompt shared with a held-out repository are excluded from its training fold. The check in proxy-check.csv is agreement with Qwen on historical prompts, not accuracy on new candidates. This analysis measures sensitivity to missing decisions and does not replace inference.

Each repository uses its own cached vectors and verdicts first. Supplemental reuse requires the exact embedding input or the exact user prompt, with the archived model digests checked. The validation system prompt and decoding options must also match. A singleton needs no vector to select it at the archived similarity threshold of -1. Multi-candidate pools missing vectors are skipped in both policies. They contribute to skipped_rankings, not uncached prompts. New decisions can change subsequent pools. Thus neither the miss count nor the gap between policies bounds the error or the eventual number of calls for a fresh run.

## Reading the data

- Recovery is total correct POG, AST and semantic matches divided by all transferred ground-truth pairs. Precision uses those same correct matches over predictions with at least one labeled endpoint, as in Figure 8. Unassessed predictions are excluded from precision. Numerators and denominators are summed across all 35 repositories before division.
- comparison.csv gives both full-dataset values and missing-data diagnostics for each omission. All reported rates and precision values are percentages. loss_pp = all-edge recovery minus variant recovery. precision_change_pp = variant precision minus all-edge precision.
- pooled.csv and by-repository.csv include counts per stage. model includes semantic promotions by the surrogate in proxy runs. estimated_accepts counts distinct missing requests predicted positive before final conflict resolution. The ms field is replay time including local I/O, not original end-to-end runtime.
- prompts and uncached count distinct prompts within each repository and variant. Rankings are counted per visit. complete_repos counts repositories with no unresolved verdicts and no skipped rankings in the variant.
- counts.zip contains score records, hashes of missing requests, file manifests, run logs and the cross-validation summary. No source code, ground-truth records or model responses are required to read the CSV tables.

## Reproduce

From ReCall Exp, with the three archived Qwen conditions under results/, the adjacent ReCall Dataset checkout, Node 24, Python 3 and NumPy, run the commands below. Allow about 20 GB temporary space. The second command extracts data for replay, without running a model.

```sh
d=RQ4/loo-replay
t=$(mktemp -d)
python3 "$d/prepare.py" "$t" > "$t/prep.log"
python3 "$d/run.py" "$t" index 6 > "$t/index.log"
python3 "$d/combine.py" "$t" > "$t/combine.log"
python3 "$d/run.py" "$t" replay 6 > "$t/run.log"
python3 "$d/report.py" "$t"
```
