# Semantic and structural FRG ablation

See results.md for pooled estimates, shared-edge diagnostics and interpretation. This experiment follows the manuscript’s FRG categories. Each category is the complement of the other. The anchors, normalized AST path, source-first loop, role tests, top-3 ranking, early stopping and one-to-one allocation stay active. Filter both FRGs before each recovery run. Labels enter only after matching for scoring, and separately in the edge-preservation diagnostic.

The replay uses exact archived prompts, preferring the original repository. The transformed and original cache pools are separate due to different context settings. Conflicting cross-repository verdicts are excluded from fallback lookup. See ../only-replay for the two missing-verdict policies and vector handling. The optional surrogate is fitted independently per condition using five repository folds. Both policies are offline estimates. Local ms values do not measure runtime with fresh inference.

The effects table partitions correct non-POG full-run matches by their presence in the two individual arms. Lost and gained in pooled.csv compare each arm with full. Differences use pooled counts before rounding. The omission range removes one repository at a time, without refitting or changing cache availability. Precision uses predictions with at least one labeled endpoint. The separate diagnostic uses exact annotated occurrences and verifies that the same source edges are compared in all four conditions.

## Run from ReCall Exp

Use the environment, archives and dependencies of ../only-replay and the original rq1-min1-qwen38-4090 results. The original archives are checked against evidence.sha256. The report checks controls against ../only-replay, ../static-relations and ../../RQ3/relations. Extract counts.zip to a fresh temporary directory to run just the final reporting step.

```sh
set -e
t=$(mktemp -d)
d=RQ4/relation-groups
prev=RQ4/loo-replay
python3 "$prev/prepare.py" "$t" > "$t/prep.log"
python3 "$prev/run.py" "$t" index 6 > "$t/index.log"
python3 -W error "$prev/combine.py" "$t" > "$t/combine.log"
python3 "$prev/run.py" "$t" ../relation-groups/replay 6 > "$t/run.log"
sh "$d/original.sh" "$t"
node --max-old-space-size=4700 "$d/diagnostic.mjs" "$t" > "$t/diagnostic.csv"
python3 "$d/report.py" "$t"
```
