"""Aggregate fixed-point, paired ReCall simulation results."""
import csv
import json
from pathlib import Path

root = Path(__file__).resolve().parent
dataset = root.parents[2] / "ReCall Dataset/javascript-obfuscator-dataset"
subjects = json.loads((dataset / "index.json").read_bytes())["subjects"]
rows = []
aggregate = {arm: dict(correct=0, assessed=0, promotions=0, anchors=0, calls=0, parseErrors=0) for arm in ("original", "obfuscated")}
implementations = set()
for s in subjects:
    name = s["subject"]
    row = dict(subject=name, originalPairs=s["originalPairs"], paired=s["transferredPairs"])
    for arm, totals in aggregate.items():
        value = json.loads((root / name / (arm+".json")).read_bytes())
        implementations.add(value["implementation"])
        score = value["score"]
        assert score["denominator"] == row["paired"]
        assert score["missingSourceCounterparts"] == score["missingTargetCounterparts"] == 0
        counts = dict(correct=score["correct"], assessed=score["assessedPredictions"],
                      promotions=len(value["promotions"]), anchors=value["anchors"],
                      calls=value["oracleCalls"]["calls"], parseErrors=len(value["parseErrors"]))
        for k, n in counts.items():
            row[arm+"_"+k] = n
            totals[k] += n
    rows.append(row)
assert len(implementations) == 1
with (root/"repositories.csv").open("w") as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
paired = sum(r["paired"] for r in rows)
base = sum(r["originalPairs"] for r in rows)
pct = lambda a, b: f"{100*a/b:.2f}%" if b else "—"
orig, obf = aggregate.values()
lines = ["# ReCall recovery after JavaScript obfuscation", "",
         f"The paired simulation covers {len(rows)} repositories and {sum(s['assets'] for s in subjects)} reviewed bundle captures. The obfuscator maps independently link {paired:,} of {base:,} original function pairs ({pct(paired,base)}). The remaining {base-paired:,} have unresolved transfer and are excluded from both arms.", "",
         "| Metric | Original | Obfuscated |","|---|---:|---:|"]
for label,a,b in [
        ("Correct pairs",f"{orig['correct']:,}",f"{obf['correct']:,}"),
        ("Recovery on paired ground truth",pct(orig["correct"],paired),pct(obf["correct"],paired)),
        ("Assessed predictions",f"{orig['assessed']:,}",f"{obf['assessed']:,}"),
        ("Precision on assessed targets",pct(orig["correct"],orig["assessed"]),pct(obf["correct"],obf["assessed"])),
        ("Unassessed predictions",f"{orig['promotions']-orig['assessed']:,}",f"{obf['promotions']-obf['assessed']:,}"),
        ("Initial POG candidate matches",f"{orig['anchors']:,}",f"{obf['anchors']:,}"),
        ("Simulated validation calls",f"{orig['calls']:,}",f"{obf['calls']:,}")]:
    lines.append(f"| {label} | {a} | {b} |")
zero=[r for r in rows if r["obfuscated_anchors"]==0]
assert all(r["obfuscated_correct"]==0 for r in zero)
lower=sum(r["obfuscated_correct"]<r["original_correct"] for r in rows)
equal=sum(r["obfuscated_correct"]==r["original_correct"] for r in rows)
lines+=["",f"Obfuscation changed pooled recovery by {100*(obf['correct']-orig['correct'])/paired:+.2f} percentage points. Recovery fell in {lower} repositories, stayed equal in {equal}, and rose in {len(rows)-lower-equal}.",
        "", f"In {len(zero)} repositories the obfuscated bundle produced zero initial POG matches. Recovery returned zero correct pairs in all {len(zero)}. Together they account for {sum(r['paired'] for r in zero):,} paired labels and {sum(r['original_correct'] for r in zero):,} correct recoveries in the original arm.",
        "", "## Method and scope", "",
        "Each released runtime asset was obfuscated separately using javascript-obfuscator 4.1.1, the default browser preset, and seed 42. Both arms use the same aligned library source inventories and isolated source graphs from the prior 35-repository experiment. The original arm uses its prepared bundle inventories and graphs. The obfuscated arm extracts fresh inventories, resolves modules, builds the bundled function graph, and computes anchors from the transformed code. Both arms rerun recovery to a fixed point with source-first exploration, radius one, role matching, AST checks, top-three embedding ranking, and one bundled match per source.",
        "", "The model qwen3-embedding:0.6b ranks candidates. An exact ground-truth oracle substitutes for the validation model and can accept only assessed pairs. POG and AST decisions remain automatic. Precision counts predictions on assessed targets. The same restricted oracle is used in both arms, including during exploration. These results characterize simulated validation on traceable functions for one preset and seed. Application behavior after obfuscation was not tested.",
        "", f"ReCall implementation digest: `{next(iter(implementations))}`. Embedding digest: `ac6da0dfba84a81fdbfbaf330198c33cd77c4cdfc53e8bc50eb581914a15621d`. Generator and simulation ran with Node.js v24.15.0.",
        "", "## Repository results", "", "| Repository | Original pairs | Paired | Original recovery | Obfuscated recovery |","|---|---:|---:|---:|---:|"]
for r in rows:
    lines.append(f"| {r['subject']} | {r['originalPairs']:,} | {r['paired']:,} | {pct(r['original_correct'],r['paired'])} | {pct(r['obfuscated_correct'],r['paired'])} |")
lines+=["", "## Reproduction", "", "Generate and verify the sibling dataset first. With the historical aligned inputs and the local Ollama embedding model available, run each subject through both arms from this directory, then aggregate.", "", "```sh",
         "python3 -c \"import json; print('\\n'.join(s['subject'] for s in json.load(open('../../../ReCall Dataset/javascript-obfuscator-dataset/index.json'))['subjects']))\" |",
         '  while IFS= read -r subject; do', '    for arm in original obfuscated; do node --max-old-space-size=16000 run.mjs "$subject" "$arm" || exit 1; done', "  done","python3 report.py","```",""]
(root/"REPORT.md").write_text("\n".join(lines))
print("\n".join(lines[:18]))
