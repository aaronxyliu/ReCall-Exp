# ReCall AST-only exhaustive baseline

The baseline uses the exact function texts and row order saved for the Jina
baseline. Those texts come from the same source-map-free staged files and
validated inventories used for both earlier baselines. The matcher reads
only that corpus. The scorer joins the saved pairs to held-out labels
after matching.

Within each repository, the baseline checks the Cartesian product of
inventoried source and bundled functions. It uses only ReCall's AST-match
predicate and retains every accepted pair, including competing predictions
for the same function. It computes the existing minification and AST
canonicalization once per distinct function text in each repository and
then compares the exact canonical forms for every pair. It discards a pair
if either form is unavailable. There is no embedding, LLM, relationship
graph, or one-to-one assignment stage.

## Replay

Run from the research workspace with the ReCall dependencies and the Jina
baseline's scoring environment installed.

```sh
run=Baseline/runs/ast-only
corpus=Baseline/runs/jina-0.5b-2026-11-17/corpus
python3 -u Baseline/ast-only/run.py "$corpus" "$run"
Baseline/embedding-jina/.venv/bin/python -B Baseline/ast-only/score.py "$run"
```

The matching command processes repositories sequentially and can resume
from fully written repository outputs. Use a fresh directory for an
independent timing measurement. `completion.json` records wall time for the
matching invocation and the sum of all repository worker times. These
measurements include normalization, exhaustive comparisons, and pair
serialization, and exclude input staging and scoring.

Each repository's `pairs.u32.gz` holds the full accepted pair set as
little-endian unsigned 32-bit integers. The first `bundle_count + 1` entries
are offsets into the remaining entries, which are zero-based source row
indices. The source rows for bundled row `b` are the half-open slice
`source_rows[offsets[b]:offsets[b + 1]]`. The row indices refer to the saved
Jina baseline's `source.json` and `bundle.json` inventories for the
corresponding repository. `match.json` records counts and measured timings.

Recovery counts a ground-truth pair once when any accepted pair identifies
that exact source. Assessed precision and cross-library misidentification
rate count distinct source identities for accepted pairs with a labeled
bundle endpoint, following the dataset scorer's library-name, original
file-hash, and span identity. `scores.json` also reports raw inventory pair
counts and ambiguity counts. This baseline emits no ranking.

`repo-timings.csv` contains measured times. `library-timings.csv` allocates
normalization cost using measured per-text timings, charging reuse to the
first occurrence. It allocates comparison cost by query count because
every query sees the same source pool. Bundle library labels are joined
after matching. Unlabeled functions remain in an unattributed row.
