# D-Bundlr predictor adapted to exact function recovery

This baseline uses the authors' [ICSE 2026 artifact](https://github.com/Anemone95/D-Bundlr)
at commit `c28a5d62efeecc46cc146c3548c71b8071ba2e89`. It uses the
[released checkpoint](https://zenodo.org/records/15034484) and its 7,330
classifier labels. It applies the released predictor to the shared frozen
bundle function inventory, then converts each top-ranked classifier label
to an exact source span. This is a function-level adaptation of the
predictor. The published debundling and dynamic verification stages are
outside this adaptation.

## Protocol

- The cohort includes the eight Webpack repositories, following the published
  prototype's Webpack scope. Source and target functions use the same
  staged inputs and validated spans as the other baseline experiments.
- Query the classifier with each original bundled-function snippet, using
  the released tokenizer, data-flow features, weights, and scoring function.
  Batched FP32 inference trims unattended padding and caches identical inputs
  across subjects. A smoke test compares the batched top prediction and
  scores against the upstream singleton predictor.
- Resolve the top label by package name, package-relative file path, and
  function name. The index includes explicitly named and directly bound
  definitions, static method/property names, and direct export aliases
  within the same file. A label must identify one exact inventory row.
  An unresolved or ambiguous top label yields no prediction. When two
  queries claim the same source row, retain a unique highest-confidence
  query. A tie leaves that source row unresolved.
- A repository with zero resolvable labels can produce zero accepted pairs.
  This check uses the staged sources and classifier vocabulary before
  inference. The evaluator retains those repositories in the full Webpack
  recovery denominator.
- The matching stages use only the saved corpus and the pinned source
  manifests. In a separate pass, the scorer computes exact recovery,
  assessed precision, and CLMR on the entire Webpack cohort and on the
  subset with an inventoried bundled endpoint and a uniquely resolvable
  correct source label. This subset is computed after matching using the
  held-out ground truth.
- The released-data audit checks exact package-version and snippet-text
  overlap separately. The audit does not change the matching or scoring
  subset and cannot establish that similar or transformed code was absent
  from the authors' training data.

## Reproduction

From the research workspace, clone the artifact at the commit above into
`Baseline/d-bundlr/upstream`. Use Python 3.12 and the pinned requirements.
Tree-sitter 0.21.3 supplies a Python 3.12 wheel and loads the same
JavaScript grammar shipped with the artifact. Place the released
`saved_models.zip` in `Baseline/d-bundlr/artifacts/`. Its SHA-256 is
`e4bd26183d0708dd8a5a6206485de374862392fcb0a51685b604549a4ec2beee`.
Place the official GraphCodeBERT config and tokenizer files in
`Baseline/d-bundlr/artifacts/graphcodebert/` from
[revision 2b0488a](https://huggingface.co/microsoft/graphcodebert-base/tree/2b0488a7bb0eefc7041f1bb2cad1ab26b0da269d).
Only the release checkpoint supplies the model weights. The optional
`full-dataset.tgz` from the same Zenodo release is for the overlap audit.

```sh
tool=Baseline/d-bundlr
corpus=Baseline/runs/jina-0.5b-2026-11-17/corpus
run=Baseline/runs/d-bundlr-webpack
db_python="$tool/.venv/bin/python"

"$db_python" -B "$tool/predict.py" "$corpus" "$run" --labels-only
node "$tool/index-source.cjs" Baseline/standalone-v2 "$(dirname "$corpus")/predictions" "$run"
PYTORCH_ENABLE_MPS_FALLBACK=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 \
  "$db_python" -B -u "$tool/predict.py" "$corpus" "$run"
"$db_python" -B "$tool/evaluate.py" "$corpus" "$run"
"$db_python" -B "$tool/audit-overlap.py" "$corpus" "$run"
```

To reproduce the descriptive comparison on the same Webpack and
label-eligible subsets, re-score the archived final RQ1 mappings with
`python3 "$tool/compare-archived-recall.py" "$run"`. That archive used
collection-aligned references and ground-truth-guided revalidation.
The rescore uses its published RQ1 score files to verify the mapping
join for every Webpack repository.

The run uses PyTorch's local Apple Metal backend. The scorer records
per-repository model inference, source indexing, and output resolution
times plus one model load. Installation, download, smoke tests, and oracle
scoring are excluded. Per-library inference times are allocations based
on new distinct query counts. Shared text is charged to its first query
and unlabelled bundled functions remain in an unattributed row.
