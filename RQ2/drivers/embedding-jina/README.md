# Jina code embedding baseline

The 35-repository run is in `../runs/jina-0.5b-2026-11-17/`. The authors'
`jinaai/jina-code-embeddings-0.5b` BF16 weights use revision
`4db235132dafbe56a8b9c5f59b59795ecf58a4a7`. The weight SHA-256 was checked
against Hugging Face. See the [workshop paper](https://openreview.net/forum?id=smR7RPdWZs)
and [model card](https://huggingface.co/jinaai/jina-code-embeddings-0.5b).

The benchmark reuses the validated function inventories from the standalone
v2 run and slices their original UTF-16 spans in the sanitized input files.
Extraction reads only these inventories and the staged files. It does not
read that run's recovery predictions. Identical texts reuse an embedding
within each role while every function identity remains a distinct candidate.
The encoder uses the model card's code-to-code prefixes, last-token pooling,
an 8,192-token limit, and all 896 dimensions. It runs the original BF16
weights with MLX on the Apple GPU. The GPU and Hugging Face float32
embeddings had cosine agreement of at least 0.99989 on a three-input smoke
test with mixed function lengths and role prefixes.

For each repository, exact float32 cosine search compares every bundle
function with every staged source function. Accept unique reciprocal top-1
pairs. Scores within 1e-6 of the maximum count as tied. Report Hit@1, @3,
and @10 and MRR@10 on ground-truth pairs with both endpoints in the
inventory. Use conservative ranks across ties at the reporting cutoffs.
The established dataset scorer gives full-cohort recovery and precision
among assessed predictions. Unassessed predictions remain separate.

The run records embedding and search seconds per repository and counts
truncated functions. Embedding times include tokenization and writing
checkpoints. Cross-repository vector reuse starts with an empty cache.
The initial search used MLX's default reduced-precision float32 matmul on
the M5. A numerical check caught this and the run resumed with
`MLX_ENABLE_TF32=0`. The initial output and logs are archived under
`reduced-precision-startup/`. The corrected search reranks those
repositories from the saved BF16-model embeddings and matches NumPy
cosine on a test that includes ties. The final wall time includes the
initial attempt and restart, even though the per-repository embedding
times on the restarted run omit reused vectors.

## Run and score

From the research workspace, after placing the official checkpoint and
tokenizer in `Baseline/embedding-jina/.model` and installing dependencies
in `Baseline/embedding-jina/.venv`:

```sh
run=Baseline/runs/jina-0.5b-2026-11-17
node --max-old-space-size=4096 Baseline/embedding-jina/extract-functions.cjs \
  Baseline/standalone-v2 Baseline/runs/standalone-v2-web-2026-11-17 "$run/corpus"

Baseline/embedding-jina/.venv/bin/python -u Baseline/embedding-jina/recover.py \
  --run "$run" --model Baseline/embedding-jina/.model

Baseline/embedding-jina/.venv/bin/python -u Baseline/embedding-jina/evaluate.py "$run"
```

To reproduce the RQ2 analysis of exact-origin ranks, identical-text ties,
and byte-identical source/bundle pairs from the completed run:

```sh
Baseline/embedding-jina/.venv/bin/python -B Baseline/embedding-jina/diagnose.py "$run"
```

The current run uses Python 3.12.16, MLX 0.32.4, MLX-LM 0.30.7,
Transformers 5.2.0, and NumPy 2.5.5. Install the pinned options from
`requirements.txt`. Extraction expects a fresh corpus directory. Recovery
can resume from committed vectors and ranked subjects after an interruption.
A lock prevents concurrent writes. Check that the process has exited before
removing a lock left by an abrupt termination.

`progress.json` and `recovery.log` record recovery progress. Each repository
writes a ranking checkpoint and the evaluator writes a compatible
`source.json`, `bundle.json`, `recovery.json`, and `score.json` to its
prediction directory. Cohort results appear in `scores.json` after all 35
repositories finish. For a checkpoint readout, add `--allow-partial` to the
evaluator. That writes `scores-partial.json`.

`repo-timings.csv` records measured source embedding, bundle embedding, and
final search time per repository. It includes embedding measurements from
completed checkpoints before the precision restart and shows their superseded
search separately. Work interrupted before a timing checkpoint is captured
by the full run wall clock.

`library-timings.csv` estimates each library's share of measured time.
Embedding time is allocated by newly embedded token counts, splitting the
cost of identical texts shared within the same repository and charging cache
hits to the repository that first embeds the text. Search time is allocated
by bundle query count. The held-out oracle supplies library labels only
after recovery. Bundle functions without those labels remain in an
unattributed row. These allocations describe the shared run and do not
measure independent per-library runs. Use `--allow-partial --timings` to
generate the timing tables for completed checkpoints.
