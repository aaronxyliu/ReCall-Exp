import csv
import json
from collections import Counter
from pathlib import Path

root = Path(__file__).resolve().parent
index = json.loads((root.parents[3] / "ReCall Dataset/javascript-obfuscator-dataset/index.json").read_bytes())
control = json.loads((root / "threshold-10-stages.json").read_bytes())
stages = ["pog-anchor", "ast-recovered", "model-recovered"]
totals = {t: Counter() for t in (10, 1)}
rows = []
for item in index["subjects"]:
    subject = item["subject"]
    previous, current = [json.loads((d / subject / "obfuscated.json").read_bytes()) for d in (root.parent, root)]
    assert previous["config"]["minFeatures"] == 10
    assert current["config"] == {**previous["config"], "minFeatures": 1}
    for field in ("implementation", "embeddingDigest", "subject", "arm", "bundleFunctions", "sourceFunctions"):
        assert previous[field] == current[field], (subject, field)
    row = {"subject": subject, "paired": item["transferredPairs"]}
    for threshold, record in [(10, previous), (1, current)]:
        score = record["score"]
        assert score["denominator"] == item["transferredPairs"]
        assert score["missingSourceCounterparts"] == score["missingTargetCounterparts"] == len(record["parseErrors"]) == 0
        counts = Counter(correct=score["correct"], assessed=score["assessedPredictions"], accepted=len(record["promotions"]),
                         denominator=score["denominator"], candidates=record["anchors"], calls=record["oracleCalls"]["calls"])
        for kind in stages:
            accepted, assessed, correct = control[subject][kind] if threshold == 10 else [record["stages"][kind][k] for k in ("accepted", "assessed", "correct")]
            for metric, n in zip(("accepted", "assessed", "correct"), (accepted, assessed, correct)):
                counts[kind+"_"+metric] = n
        for metric in ("accepted", "assessed", "correct"):
            assert counts[metric] == sum(counts[kind+"_"+metric] for kind in stages)
        totals[threshold].update(counts)
        row.update({f"{key}_{threshold}": n for key, n in counts.items() if key != "denominator"})
    rows.append(row)
with (root / "repositories.csv").open("w") as stream:
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
old, new = totals.values()
pct = lambda n, d: f"{100*n/d:.2f}%"
lines = ["# Obfuscated recovery with one versus ten property operations", "",
         f"Both runs used the same {len(rows)} repositories and {new['denominator']:,} traceable source–bundle pairs. Each run used the same obfuscated code, ReCall implementation, recovery settings and embedding model digest, with the minimum number of property operations changed from ten to one for both sides of POG anchor matching.", "",
         "| Metric | Minimum 10 | Minimum 1 |", "|---|---:|---:|"]
for label, key in [("Initial POG candidates","candidates"), ("Accepted pairs","accepted"), ("Assessed predictions","assessed"), ("Correct pairs","correct"), ("Simulated validation calls","calls")]:
    lines.append(f"| {label} | {old[key]:,} | {new[key]:,} |")
for label, key in [("Recovery","denominator"), ("Assessed precision","assessed")]:
    lines.append(f"| {label} | {pct(old['correct'],old[key])} | {pct(new['correct'],new[key])} |")
lines += ["", "| Accepting stage | Accepted, min 10 | Correct, min 10 | Accepted, min 1 | Correct, min 1 | Incorrect assessed, min 1 | Unassessed, min 1 |", "|---|---:|---:|---:|---:|---:|---:|"]
for name,kind in zip(("POG","AST","Simulated validation"),stages):
    a,b,c = [new[kind+"_"+k] for k in ("accepted","assessed","correct")]
    lines.append(f"| {name} | {old[kind+'_accepted']:,} | {old[kind+'_correct']:,} | {a:,} | {c:,} | {b-c:,} | {a-b:,} |")
up=sum(r["correct_1"]>r["correct_10"] for r in rows)
equal=sum(r["correct_1"]==r["correct_10"] for r in rows)
formerly_seedless = [r for r in rows if r["candidates_10"] == 0]
lines += ["", f"Recovery increased in {up} repositories, was unchanged in {equal}, and decreased in {len(rows)-up-equal}.",
          "", f"Of the {len(formerly_seedless)} repositories with zero initial POG candidates at minimum ten, {sum(r['candidates_1'] > 0 for r in formerly_seedless)} produced candidates at minimum one. The pipeline recovered {sum(r['correct_1'] for r in formerly_seedless):,} of their {sum(r['paired'] for r in formerly_seedless):,} assessed pairs.",
          "", "Each accepted pair is counted once at the stage that accepted it. Correctness is measured only on labeled bundle targets. The validation stage uses real embedding rankings with an exact oracle for acceptance. These results apply to the default javascript-obfuscator 4.1.1 preset with seed 42.",
          "", "To reproduce the treatment from this directory, run `python3 run-all.py`. Run `python3 summarize.py` to rebuild the comparison with the saved threshold-10 control.", ""]
(root / "REPORT.md").write_text("\n".join(lines))
print("\n".join(lines[:22]))
