# Recover library functions across 35 repositories

Recover a partial one-to-one mapping from function definitions in the
captured JavaScript to the exact originating definitions in the supplied
library source packages. Process every repository in `subject-list.json`
in the listed order, one repository at a time in this invocation.

For each `subjects/<subject>/`, read `input/source.json` and
`input/bundle.json`. Resolve paths relative to `input/`. Use the listed
files and manifest metadata for that repository as your recovery evidence.
Keep each package root, version, and file identity distinct.

You control the matching approach. You may write, test, and revise
general-purpose scripts during this task and reuse them for later
repositories. Inspect the current repository before committing to matches.
A unique function-body match alone may point to a different build of the
same package. Use surrounding module code, imports, enclosing definitions,
or call sites to resolve plausible alternatives. Accept each source and
bundle definition at most once. Abstain when the exact origin is uncertain.

The host has preflighted the inputs for source-map material. You may use live web search to
consult general documentation for tools, parsers, and language syntax.
Use staged code and manifest metadata alone as correspondence evidence. Source maps, embedded map payloads,
map-derived hints, prior predictions, external recovery implementations,
ReCall, and ground truth are outside the task. Code that constructs maps
and empty map placeholders can be analyzed as ordinary code. If actual
mapping data remains, exclude the affected material from inference,
document it, and continue with usable inputs.

Save these files in each repository's `out/` directory:

- `source.json` and `bundle.json` contain a `functions` array. A function
  record contains `id` (a unique string), `unit` (the exact manifest file
  ID), and `span` (a zero-based, half-open `[start, end]` in UTF-16 code
  units). Include inventoried functions even when unmatched. Use spans
  from the supplied file text, preserving line endings. An exported
  declaration starts at `function` or `async`, after `export` and
  `default`. For example, `export function f(){}` has span `[7, 21]`.
  Methods include the method key and modifiers. An arrow expression
  excludes the variable declaration and surrounding parentheses.
- `recovery.json` contains a `promotions` array of `{sourceId, bundleId}`
  records, one per accepted pair.
- `status.json` contains `subject`, `status` (`completed`, `partial`, or
  `blocked`), and `skippedFiles` with reasons. Save valid partial results
  when input or processing issues prevent completion.

Before moving on, run `node validate-spans.cjs SUBJECT` from the workspace
root. This checks parser boundaries and one-to-one references using only
staged inputs. To inspect valid boundaries for a particular file, run
`node validate-spans.cjs SUBJECT --list source|bundle FILE_ID`, choosing
the appropriate side. Correct invalid spans with the parser. If a file
cannot be validated, record the limitation in the repository's status and
retain its valid partial output. Keep input files unchanged.

Attempt all 35 repositories. Save your analysis scripts and summarize the
number completed, partial, and blocked with reasons and output locations.
Leave evaluation to the separate evaluation process.
