# Qwen's stated reasons for persistent false negatives

The explanation-enabled replay covered 1,422 ground-truth-positive pairs rejected in the final RQ1 validation audit. It returned T for 403 pairs (28.34%) and F for 1,019 (71.66%). The table summarizes the statements accompanying the 1,019 persistent rejections.

| Reason given | Pairs | Share of persistent rejections | Example claim |
|---|---:|---:|---|
| Claimed change in behavior | 467 | 45.83% | A rewritten conditional reverses a branch, changes a return value, or omits a required operation. |
| External bindings or missing context | 207 | 20.31% | Bundled bindings `e` and `r` cannot be confirmed as the renamed `randomSecretKey` and `getPublicKey`. |
| Helper inlining or constant substitution | 152 | 14.92% | An inline body is treated as different from the source's call to `getDirectiveHandler`. |
| Build or runtime specialization | 131 | 12.86% | A branch controlled by `process.env.__NEXT_CLIENT_SEGMENT_CACHE` is absent from one form. |
| Scope or argument correspondence | 62 | 6.08% | A minified callback allegedly shadows an outer binding, or an argument allegedly moves to a different position. |

A rule-based pass processed every saved response, and representative responses were inspected to refine the rules. The pass assigns one group per persistent rejection. When several cues occur, it applies the following precedence in order: build or runtime specialization, inlining or constant substitution, scope or argument correspondence, then external bindings or missing context. Among the persistent rejections, 130 matched cues from more than one of these specific groups. The broader behavior category covers the remaining concrete claims. These counts describe the explanations' wording; determining whether a claim is correct requires checking the function bodies and surrounding context.

Of the 1,019 persistent rejections, 553 hit the output token limit. The categories use the text available before the cutoff. [Pair-level labels](FN-CLASSIFICATION.json) record the chosen group, matching text, other matched cues, and token-limit status.

## Manuscript wording

To characterize Qwen's false rejections, we replayed 1,422 ground-truth-positive pairs with a prompt requiring a verdict and an explanation. Qwen accepted 403 pairs on replay (28.34%). For the remaining 1,019 rejections, a rule-based coding of the saved explanations most often found claims of changed behavior (467, 45.83%), followed by uncertainty about bindings or context (207, 20.31%), inlining or constant substitution (152, 14.92%), build or runtime specialization (131, 12.86%), and scope or argument correspondence (62, 6.08%). These categories summarize Qwen's stated reasons. The replay reached the output token limit on 553 of the persistent rejections.
