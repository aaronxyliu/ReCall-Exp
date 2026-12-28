# Static function relation ablation on RQ4

The control for each dataset is ReCall with all six FRG edge types and LLM validation disabled. Each condition uses the same 35 repositories from seven bundlers. Ground-truth sets differ across conditions because some labels do not transfer. Compare arms within a condition. A comparison of percentages across conditions describes the retained samples and does not isolate a causal effect of obfuscation on identical pairs.

## Method

- Extract only source and bundle function inventories, source and bundle graphs, initial POG anchors and resolved settings from the archived RQ1/RQ4 runs. Check transferred or original label files against the data index. No source maps, prior predictions, embeddings, model calls, cached verdicts, or simulated model judgments are supplied to the matcher. The labels are used for scoring and consistency checks only.
- Use the frozen RQ1 runtime with the same no-LLM branch as the RQ3 static comparison. Start each variant with its original POG matches (minimum one property operation). Filter both graphs, then iterate first-hit normalized AST matching in the original source and bundle order with one-to-one allocation until convergence. The static path explores undirected one-hop neighborhoods. The edge-role filter in the full pipeline occurs after AST matching and is not used here.
- Compare all edges and no edges (POG only). For each of seven groups, remove the group or retain only that group. The first four groups match Table 7. The remaining three disaggregate Other. Two extra variants use the union of the structural groups or of the semantic groups. Each repository runs all 18 variants in a single process. Every variant starts with fresh match state. Deterministic parsing and minification caches are shared.
- sibling = Source-order proximity, contains = Lexical containment, call = Call. Other groups argument-reference, callee-callback and binding-reference (Passes argument, Receives argument, Function reference). Structural combines sibling and contains. Semantic combines call and Other.
- Count one-to-one pairs pooled over repositories. Recovery divides correct matches by all ground-truth pairs. Precision divides correct matches by predictions with at least one labeled endpoint. The ground truth never changes between variants of one condition.

## Files and interpretation

- pooled.csv and by-repository.csv provide the variant counts. The columns lost and gained compare the sets of correct pairs with the all-edge static control. Net loss is lost minus gained. A positive loss_pp means removing edges decreased recovery. net_loss_pct_of_all_ast divides net loss by the all-edge control's correct matches beyond POG.
- effects.csv contrasts leave-one-group-out and single-group-only results. The latter always include initial anchors. only_gain_pp excludes the POG contribution. Sensitivity to omitting each repository in turn is in sensitivity.csv. Bundler-level counts are in by-bundler.csv.
- reachable is the union of correct POG matches and true pairs present in any processed pre-AST candidate pool. It includes candidates after a possible early stop. It measures opportunity in the static run, not actual recovery, post-ranking recall or the full pipeline's FRG recall.
- overlap.csv counts each additional correct AST pair in the all-edge control by which single-group arms also recovered it. diagnostics.csv summarizes this distribution. A zero mask means no one group alone recovered that pair. Alternative matching orders and one-to-one conflicts can also change these sets.
- worker-times.csv contains wall seconds per repository process. loop_ms includes graph filtering, validation of inputs, candidate logging and matching. It excludes scoring, process startup and original input preparation. Summed worker and loop times differ from parallel elapsed time.
- The original 35-repository static results are checked against RQ3/sim-ablation/by-repository.csv for all 350 shared rows. Compare these with static-only runs. Full-pipeline or proxy-assisted results have different controls.

## Reproduction

Use Node 24.15.0, Python 3, tar, the archived evidence under results/, RQ1/runtime with dependencies, and the four adjacent ReCall Dataset indexes and label files. Run from ReCall Exp with approximately 10 GB of temporary storage.

```sh
d=RQ4/static-relations
t=$(mktemp -d)
python3 "$d/prepare.py" "$t"
python3 "$d/run.py" "$t" 6
python3 "$d/report.py" "$t"
python3 "$d/diagnostics.py"
```

## Recorded run

All 140 repository/condition jobs finished in 181.02 seconds with six parallel workers, after 4.89 seconds of archive preparation. This excludes building the original graphs and anchors, and is not a cold end-to-end tool runtime. All 2,520 variants reached a fixed point. The 350 shared control rows matched the previous static runs, including AST check counts. Neither inference nor embedding generation was used. The run-records.zip file contains the label checksums, archived run paths, raw counts, masks, worker timings and batch logs. Extract it into an empty scratch directory to rerun the two reporting scripts without graph extraction or matching. In the sensitivity and bundler reports, all-semantic means removing Call and all three Other relations together, and all-structural means removing both structural groups together.
