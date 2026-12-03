# Codex function recovery baseline

## Standalone 35-repository run

Copy `standalone-v2/` into an isolated environment with Node.js and a clean,
authenticated Codex CLI profile without connectors. From the copied folder,
run one command:

```sh
sh run.sh
```

The launcher passes the revised `STANDALONE-PROMPT.md` to Codex once. The
prompt processes the 35 repositories one by one and writes predictions to
`subjects/<subject>/out/`. It uses the bundled `validate-spans.cjs` and
Babel parser 7.28.5 to check exact function node boundaries, manifest IDs,
and one-to-one predictions from the staged code.
The parser preflight covered 56,994 manifest file records. It identified
13 iScroll build fragments in `webpack/bailicangdu--vue2-elm` that do not
parse as standalone files. The agent can record those files as skipped and
continue with the repository's usable inputs.

The host-side `prepare-standalone.cjs` verifies all staged file hashes, then
checks scripts for concrete embedded map objects and map payloads. It
blanks detected map data while preserving UTF-16 offsets and line
terminators. Map-producing code and empty map placeholders can be analyzed
as ordinary JavaScript. See `standalone-v2/preflight.json` for counts.
The original standalone workspace and previous result files remain
available for reproducing the first run.

## Single-repository pilot command

Copy the chosen directory, for example `subjects/bun/RockwellShah--filekey`,
into an isolated VM or container with a clean, authenticated Codex CLI and
your pinned local analysis tools. Expose only that subject directory. Keep the
research workspace, other subjects, evaluation receipts, source maps, and
previous sessions outside the environment. Use a fresh Codex profile with no
connectors or MCP servers, and start in the copied directory.

```sh
codex --ask-for-approval never \
  -c 'web_search="disabled"' \
  -c 'sandbox_workspace_write.network_access=false' \
  exec --skip-git-repo-check --sandbox workspace-write --json - \
  < PROMPT.md > codex-events.jsonl
```

This disables web search and network access for agent commands. The client
still needs its model service. Filesystem isolation comes from the VM or
container. Run from a fresh copy for every invocation.
[Non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode)
· [Sandbox settings](https://learn.chatgpt.com/docs/agent-approvals-security)

## Inputs

The staged cohort uses independent package exports. The first 15 came
from `ReCall Exp/results/rq1-real-latest-2026-11-10`. The other 20 were
prepared from the pinned qualification origins and exported under
`ReCall Exp/results/codex-baseline-input-preparation-2026-11-16/exports`.
See `cohort.json` for coverage. The preparation script uses the dataset's
canonical subject list and accepts additional independent exports via
`--exports PATH` with the same `SUBJECT/input/` layout.

The pinned `cmdk@0.2.1` archive for Dokploy contains two entries that
normalize to `dist/index.js`. After verifying the archive against both
recorded digests, preparation kept one copy of the byte-identical entries.
The preparation directory retains the archive and the verification note.

Only manifest-listed source and captured JavaScript files are copied. Inline
and external source-map directive comments are blanked before inference.
Blanking preserves UTF-16 offsets and line terminators. The preparation
receipt records original and staged hashes and the number of directives
removed. Receipts stay with the evaluator. Use the same staged inputs for
the primary ReCall comparison.

## Evaluation

On the research host, run the following from the directory containing
`Baseline`, after copying the run's `out/` to a local path.

```sh
python3 Baseline/baseline.py score bun/RockwellShah--filekey \
  --out /path/to/returned/out > score.json
```

The adapter validates spans, one-to-one allocation, and input hashes. It
restores the original file text for scoring so that comment blanking does
not change file identity. The dataset scorer computes correct targets,
the full oracle denominator, and oracle-scoped pair precision. Keep timed
out subjects in the denominator and retain any valid partial results.
Use zero accepted pairs for runs that emit no usable predictions, with the
failure status recorded separately.

Freeze the Codex version, model, reasoning settings, tools, time budget,
and retry policy before collecting results. Save the prompt, JSONL trace,
status, wall-clock time, and per-subject score for each run. Report pooled
recovery and oracle-scoped precision on the same subjects. Use a frozen,
blind ReCall run for the primary comparison. The archived RQ1 revalidation
result used ground truth to select requests for rechecking.
