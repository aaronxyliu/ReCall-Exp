# RQ4 single-relation-only replay

This is the companion to ../loo-replay. The three transformed RQ4 conditions use the same repositories, transferred ground-truth files, model archives and two missing-data policies as that experiment. It runs offline. The results contain no new Qwen or embedding inference.

## Method

Each subject starts with its original POG anchors. Filter both the source and bundle FRGs to the retained relation group. Use the frozen source-first recovery loop with normalized AST matching, edge-role filtering, top-3 cosine ranking, semantic validation, early stopping, one-to-one allocation and repeated expansion to a fixed point. The full arm reproduces the archived ordered matches, stages and rounds. No full-run predictions are supplied as extra anchors. Ground truth is loaded by the matcher script only after every variant has finished and is used solely for scoring.

- full retains all six edge types. pog retains none.
- sibling, contains and call retain source-order proximity, lexical containment and calls respectively.
- other keeps argument-reference, callee-callback and binding-reference. The three individual keys are also evaluated separately.
- cache accepts semantic matches only with an exact archived positive Qwen decision. Missing responses cannot promote a match. The next ranked candidate can still be tried within the original budget.
- proxy is a second run using the same exact responses and a cross-fitted logistic regression on code features for missing verdicts. The five folds are split by repository. The model is trained on archived decisions from other folds in the same condition, excluding prompts shared with the held-out repositories. Historical agreement does not establish the accuracy of previously unobserved requests.
- Both variants use the same archived vector and verdict lookup as ../loo-replay, preferring the original repository. Multiple candidates with incomplete vectors skip that ranking. Singletons require no cosine comparison at threshold -1. Misses can change subsequent recovery in either direction. Neither variant gives bounds on a new end-to-end run.

## Files

results.md displays the pooled results. comparison.csv pairs both missing-data policies. without-vs-only.csv joins the four grouped results to the previous leave-one-out experiment. pooled.csv and by-repository.csv include the individual stage counts. Recovery is correct / all transferred pairs. Precision is correct / all predictions with at least one labeled endpoint. Percentages use pooled counts. The model column includes any proxy-based semantic recoveries in proxy rows. ms records local replay time, not fresh inference time. The uncached counter counts distinct missing validation prompts within a repository and variant. skipped_rankings counts events. The two diagnostics have different denominators.

overlap.csv partitions the all-edge control's correct non-POG matches by which single-group runs also recover them. Bit values 1, 2, 4 and 8 denote sibling, contains, call and other. Mask zero means none of the four runs recovered the match. Matching conflicts, differing paths and cache availability all affect these overlaps.

counts.zip contains the raw score records, overlap counts, job manifests and logs, excluding code and model-cache content. Audit checks compare the full control with prior end-to-end results, the POG control with saved POG predictions and all edge counts with the corresponding static experiments.

## Reproduction

Run from ReCall Exp using the same Node 24 and Python 3 + NumPy setup as ../loo-replay. Requires the RQ4 archives, sibling dataset checkout, frozen runtime, original leave-one-out and static comparison tables, and about 20 GB temporary disk space. Output goes to RQ4/only-replay. The existing leave-one-out and manuscript files are read-only inputs.

```sh
d=RQ4/only-replay
prev=RQ4/loo-replay
t=$(mktemp -d)
python3 "$prev/prepare.py" "$t" > "$t/prep.log"
python3 "$prev/run.py" "$t" index 6 > "$t/index.log"
python3 -W error "$prev/combine.py" "$t" > "$t/combine.log"
python3 "$prev/run.py" "$t" ../only-replay/replay 6 > "$t/run.log"
python3 "$d/report.py" "$t"
```

To regenerate all tables without rerunning matching, unzip counts.zip into an empty temporary directory and pass its path to report.py. Keep the two sibling results directories for cross-checks.
