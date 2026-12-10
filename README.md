# ReCall paper experiments

This repository contains the manuscript, recovery inputs, experiment drivers, predictions and scoring evidence. Start with the **saved-results** commands to check the paper without serving a model. Fresh inference requires the model files and hardware described under the corresponding question.

| Manuscript question | Evidence and entry point |
|---|---|
| RQ1 · Recovery performance and failure analysis | [35-repository inputs](RQ1/manifest.json), [RTX 4090 protocol and Tables 4–5](results/rq1-min1-qwen38-4090/PROTOCOL.md), [Table 6 pair classifications](results/rq1-min1-qwen38-4090/failure-analysis/table6-pair-classification.csv) |
| RQ2 · Comparison with four recovery methods | [Table 7 baseline scores and drivers](RQ2/), [earlier ReCall comparison run](RQ1/final-results/PROGRESS.md) |
| RQ3 · Settings and ablation | [Fig. 5 dataset and predictions](RQ3/source-matching-pairs/), [fast comparison samples](RQ3/fast/), [POG threshold analysis](results/pog-table4-simulation/RESULTS.md) |
| RQ4 · Obfuscated code | [Paired simulation](results/javascript-obfuscator-35/REPORT.md), [threshold comparison](results/javascript-obfuscator-35/minFeatures-1/REPORT.md), [Mellum experiment and inputs](RQ4/README.md) |
| RQ5 · Downstream security analysis | [Draft section](manuscript/sections/rq5.tex). The evaluation lists this question, but the section is not included in the compiled manuscript. There is no completed measurement to reproduce. |

## Setup and input checks

Run shell examples from **ReCall Exp** unless a command changes directory. Keep the runtime checkout at `../ReCall` and the dataset checkout at `../ReCall Dataset`. RQ2 fresh runs also use the sibling `../Baseline` artifact workspace. Use Node.js 24.15.0, npm and Python 3.10 or later. Figure generation needs Matplotlib. Tectonic builds the manuscript.

```sh
npm ci
npm --prefix ../ReCall ci
python3 -m pip install matplotlib
npm test
python3 RQ1/reproduce.py --verify-only
mkdir -p manuscript/build
(cd manuscript && tectonic --outdir build main.tex)
```

The input check verifies the hashes of all **35** archived source/bundle packages and their ground-truth files. The original cohort contains **282 library instances and 58,128 pairs**. The [dataset collection guide](scripts/function-ground-truth/README.md) describes capture, source-map processing and function ownership. Only the scorer receives ground truth in real-model runs.

## RQ1 · Tables 4, 5 and 6

**Recompute the published counts.** The current Tables 4–6 use one property operation (`minFeatures=1`) and Qwen3.8-27B. Each `evidence.tar.gz` contains a complete successful run and independent score. The report normally reuses per-repository `table-counts.json`. To recompute from raw events without modifying any released result, make an empty working directory, link only the archives and compare the regenerated files.

```sh
evidence="$PWD/results/rq1-min1-qwen38-4090"
labels="$PWD/../ReCall Dataset/qualified-dataset"
(cd "$evidence" && shasum -a 256 -c evidence.sha256)
scratch=$(mktemp -d)
for file in "$evidence"/*/*/evidence.tar.gz; do
  relative=${file#"$evidence"/}
  mkdir -p "$scratch/$(dirname "$relative")"
  ln -s "$file" "$scratch/$relative"
done
python3 "$evidence/report.py" "$labels" "$scratch"
cmp "$scratch/table4.csv" "$evidence/table4.csv"
cmp "$scratch/table5.csv" "$evidence/table5.csv"
```

Table 4 should give **53,516 / 58,128 recovered (92.07%)**, **94.95% matched-source precision**, and **29,518 / 58,128 admitted correct POG anchors (50.78%)**. Table 5 pools the counts for each stage. Its model row has 6,955 TP, 436 FP, 96 FN and 3,262 TN. Neighborhood ranking includes embedding retrieval and cache lookups. The protocol defines the different stage denominators.

For Table 6, verify the explanation files and tally the assigned category once per original error. The shares use all 436 original false positives or all 96 original false negatives, including changed verdicts. The ledger preserves the explanation source used for each pair.

```sh
(cd "$evidence/failure-analysis" && shasum -a 256 -c results.sha256)
python3 - <<'PY'
import csv
from collections import Counter
from pathlib import Path
p = Path('results/rq1-min1-qwen38-4090/failure-analysis/table6-pair-classification.csv')
rows = list(csv.DictReader(p.open()))
assert len(rows) == len({r['pair_id'] for r in rows}) == 532
totals = Counter(r['error_type'] for r in rows)
for (kind, reason), count in Counter((r['error_type'], r['category']) for r in rows).items():
    print(kind, reason, count, f'{100 * count / totals[kind]:.2f}%')
PY
```

**Fresh RTX 4090 inference.** Use the frozen source under `RQ1/runtime`, which shares installed dependencies with the sibling ReCall checkout. Verify its source hashes. Use llama.cpp commit `08dc1cea9e96f2f6fab5ba0dcb29d5f2b802090d`. The [server command record](results/rq1-min1-qwen38-4090/server-commands.txt) gives both llama-server invocations. Substitute the local binary and weight paths. Start the Qwen3.8-27B validator on loopback port 18421 and the Qwen3-Embedding-0.6B server on 18422 with last-token pooling. Verify the weight hashes in the protocol. Run `python3 "$evidence/adapter.py"` in another terminal to expose the Ollama-compatible interface on 18423. The paper run used a 16,384-token validator capacity for its first 23 successful repositories and 32,768 from DrawDB onward. A uniform 32,768-token replay accommodates the longest inputs and can affect timing.

```sh
(cd RQ1/runtime && shasum -a 256 -c ../../results/rq1-min1-qwen38-4090/runtime-hashes.txt)
python3 "$evidence/cohort.py" --workspace .. --runtime RQ1/runtime --node "$(command -v node)" \
  --out "$PWD/results/rq1-fresh" --subject bun/RockwellShah--filekey
# Omit --subject to run the entire cohort in the same output directory.
python3 "$evidence/report.py" "$labels" "$PWD/results/rq1-fresh"
```

The cohort driver skips completed archives and records fresh events for new subjects. For a blind explanation replay, copy the [failure-analysis directory](results/rq1-min1-qwen38-4090/failure-analysis/) to a fresh output area with the replay scripts and prompt only, reproduce the model deployment in `protocol.json`, and run `replay.py` with the absolute path to `RQ3/source-matching-pairs`. The replay script launches the server itself. After the primary run, use `supplement.py` to extend truncated answers and `report.py` to verify pair coverage. The original classification is an interpretation of the explanation text. New responses require review before assigning categories. Some surrounding manuscript prose still quotes the older run; the commands above reproduce the numbered tables.

## RQ2 · Table 7 baseline comparison

The ReCall row in Table 7 uses the earlier **49,867 / 58,128 (85.79%)** result and **98.69% assessed-target precision**. Its [protocol](RQ1/final-results/protocol.json) records the ground-truth-guided recheck. Use this historical row when reconstructing Table 7. Tables 4–6 use the later Qwen3.8 run.

| Baseline | Saved score | Fresh run procedure |
|---|---|---|
| AST-Match | [scores](RQ2/ast-only.json), 62.79% recovery | Use the staged JCE function corpus, run the exhaustive matcher, then run its independent scorer. [Commands](RQ2/drivers/ast-only/README.md) |
| JCE-0.5B | [scores](RQ2/jce.json), 9.16% recovery | Extract the indexed texts, load the pinned Jina BF16 weights, embed both roles, run cosine search and score the assignments. The released implementation uses reciprocal top-1 matching. [Model revision, dependencies and commands](RQ2/drivers/embedding-jina/README.md) |
| D-Bundlr | [scores](RQ2/d-bundlr.json), 1.30% recovery | Use the eight Webpack repositories. Load the released classifier and labels, index source spans, predict and evaluate. Select `webpackRecovery`, `webpackPrecision` and `webpackCLMR` for the published cohort. [Checkpoint hash and commands](RQ2/drivers/d-bundlr/README.md) |
| Codex | [execution and scoring record](RQ2/codex.json), 995 / 58,128 (1.71%) | Run the [recorded prompt and launcher](RQ2/drivers/codex/) in a fresh isolated copy of the staged standalone-v2 inputs. Score in the host workspace. [Staging and evaluation](RQ2/drivers/README.md) |

To read the saved recovery and precision values for the four baselines, run:

```sh
python3 - <<'PYTHON'
import json
from pathlib import Path
for file, group, recovery, precision in [
    ('ast-only', 'aggregate', 'recoveryRate', 'assessedPrecision'),
    ('jce', 'aggregate', 'fullCohortRecovery', 'assessedPrecision'),
    ('d-bundlr', 'aggregate', 'webpackRecovery', 'webpackPrecision'),
    ('codex', 'allSubjects', 'recovery', 'assessedPrecision'),
]:
    row = json.loads(Path(f'RQ2/{file}.json').read_bytes())[group]
    print(f'{file:10} {row[recovery]:.2%} recovery, {row[precision]:.2%} precision')
PYTHON
```

For fresh baseline runs, use the original sibling `Baseline/` layout. The code snapshot in `RQ2/drivers/` contains the adapters, scorer, input preparation and prompt. The sibling workspace supplies staged subjects, validated spans and the JCE corpus used by the other baselines. Follow each adapter’s instructions from the **parent research workspace**. The score JSONs included here can be inspected without those large artifacts. The Codex record for the 23:53 row identifies GPT-6.1-Sol with medium effort; the manuscript describes GPT-6.2-Sol with high effort. The saved record establishes the provenance of the reported score. A new agent session can yield different mappings.

## RQ3 · Fig. 5, fast model comparison and threshold sensitivity

The [pair manifest](RQ3/source-matching-pairs/manifest.json) records the ordering seed, label counts and checksums. ReCall reached 18,824 distinct location pairs. A bundled span mapped to the proposed source is positive; a span mapped to another source is negative. Excluding 8,075 unmapped spans leaves **7,051 matches and 3,698 nonmatches**. All six local models use these 10,749 pairs. Qwen3.8 uses the archived RQ1 judgments and latencies. The five other local validators use fresh predictions. The hosted GPT row uses the earlier 3,617-pair sample.

```sh
pairs="$PWD/RQ3/source-matching-pairs"
python3 "$pairs/validation/report.py"
python3 "$pairs/validation/manuscript_figure.py"
```

The first command checks the ordered prediction IDs and recomputes local scores. The second joins the five local runs, the RQ1 traces and the hosted result, and writes `manuscript-figure-5.csv` and `manuscript-figure-5.pdf` beside the script. To reconstruct the pairs, run `python3 "$pairs/build.py" "$evidence" "$labels" --evaluation full` in a working copy of the dataset. For fresh predictions, copy the dataset to a new working directory with the evaluation file, manifest, benchmark script, protocol and prompt. Put the five GGUF files at the paths specified by `validation/benchmark.py` or adapt those deployment paths. Run that script on a 4090 using the pinned binary and weights in [protocol.json](RQ3/source-matching-pairs/validation/protocol.json). Use an empty predictions directory for a new run because the driver resumes matching CSVs.

**Fast model comparison.** Two fixed one-fifth samples are available. Pick one and use exactly the same file and prompt for all models in that comparison.

| File | Population | Matches / nonmatches |
|---|---|---|
| [Original fast sample](RQ3/fast/sample.jsonl.gz) | 3,617 of 18,086 earlier labeled pairs. Use this to compare with the historical hosted row. | 2,096 / 1,521 |
| [Current fast sample](RQ3/fast/current-one-fifth.jsonl.gz) | 2,149 of the current 10,749 labeled Fig. 5 pairs. Rebuild with `python3 RQ3/fast/build_current_sample.py`. | 1,400 / 749 |

Start one candidate model on `127.0.0.1:18409` using the Fig. 5 settings (32,768-token context, one slot, thinking and prompt caching disabled). From a fresh results directory, run the following. The model name is a filename prefix; the endpoint determines which model answers. The runner warms up once, sends only the prompt and code, and records one outcome and duration per pair.

```sh
fast="$PWD/RQ3/fast"
out=$(mktemp -d)
(cd "$out" && python3 "$fast/validate.py" candidate "$fast/current-one-fifth.jsonl.gz")
```

Use `sample.jsonl.gz` for the original fast comparison. Precision is TP/(TP+FP), recall is TP/(TP+FN), and latency is the mean of the per-pair seconds. For POG threshold sensitivity, run `python3 scripts/rq1/run-pog-size-sensitivity.py --out /path/to/new-directory` with the local historical inventory cache `results/autodl-rq1-strict-2026-11-14`. This command evaluates anchor thresholds 10 and 1 without inference. The [extended threshold analysis](results/pog-table4-simulation/RESULTS.md) distinguishes replayed model verdicts and oracle-assisted simulation. The manuscript’s component ablation subsection is still a placeholder.

## RQ4 · Obfuscated JavaScript

The obfuscator transforms the captured bundles while retaining the reference sources. Of 58,128 original pairs, 51,609 have transferable labels. The dataset README in `../ReCall Dataset/javascript-obfuscator-dataset/` gives the pinned javascript-obfuscator version, seed, build and label-transfer commands. Use the transferred denominator for both arms of the paired comparison.

```sh
python3 results/javascript-obfuscator-35/report.py
python3 results/javascript-obfuscator-35/minFeatures-1/summarize.py
```

These commands aggregate the saved oracle-assisted simulation. To repeat inference with **Mellum2.1-12B-A2.5B** at threshold one, use the [real-model protocol](results/javascript-obfuscator-35-mellum-min1-4090/PROTOCOL.md). Its `start.sh` specifies weights, hashes, llama.cpp ports and GPU settings. On the 4090 the work directory is `/root/mellum-obfuscated-min1`. The driver expects the runtime under `runtime/`, obfuscated bundles and labels under `data/`, and the released inputs and Node binary under `/root/recall-dec2/`. Run `bash start.sh` in a fresh deployment. After all 35 subjects finish, run `python3 report.py --results results --index data/index.json` there. A valid complete run has 35 scores, 35 evidence archives and a cohort CSV. RQ4 reports the Mellum [bundler results](results/javascript-obfuscator-35-mellum-min1-4090/table4.csv) and [stage results](results/javascript-obfuscator-35-mellum-min1-4090/table5.csv).

## Archive and data availability

[Archive inventory](archive/2026-12-03-rq-reorganization/moves.tsv) maps former locations to preserved copies. It includes exploratory pilots, superseded 26-repository runs, old roadmaps, migration material and superseded drivers. Read the [previous README](archive/2026-12-03-rq-reorganization/README-original.md) for their historical layout. Large historical caches remain local. Active code keeps original evidence paths where paths are part of a manifest or an active job. The manuscript's appendices and their LaTeX inputs remain with the paper.
