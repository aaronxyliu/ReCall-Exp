"""Sweep own-body operation thresholds on the frozen cdnjs self-query corpus."""
import csv
import json
from collections import Counter
from pathlib import Path

corpus = Path(__file__).resolve().parents[2] / 'results/pog-cdnjs40-pool-2026-11-23'
functions = json.loads((corpus / 'functions.json').read_text())
controls = json.loads((corpus / 'summary.json').read_text())['thresholds']
assert len({f['id'] for f in functions}) == len(functions) == 89258
assert len({f['library'] for f in functions}) == 40
rows = []
for threshold in range(1, 11):
    eligible = [f for f in functions if f['extractionStatus'] == 'ok'
                and f['pogHash'] and f['propertyOperations'] >= threshold]
    pooled = Counter(f['pogHash'] for f in eligible)
    local = Counter((f['library'], f['pogHash']) for f in eligible)
    unique = sum(n == 1 for n in pooled.values())
    proposals = sum(pooled[h] for (_, h), n in local.items() if n == 1)
    correct = sum(n == 1 for n in local.values())
    candidates = sum(n*n for n in pooled.values())
    if str(threshold) in controls:
        control = controls[str(threshold)]
        assert (len(eligible), unique, candidates) == (
            control['eligibleFunctions'], control['globallyUniqueFunctions'],
            control['allEqualFingerprintPairsIncludingSelf'])
        assert (correct, proposals) == {1:(44475,73092),10:(12806,13426)}[threshold]
    rows.append(dict(threshold=threshold,eligible=len(eligible),globally_unique=unique,
                     unique_pct=100*unique/len(eligible),all_candidate_pairs=candidates,
                     all_candidate_precision_pct=100*len(eligible)/candidates,
                     correct_proposals=correct,proposals=proposals,
                     proposal_precision_pct=100*correct/proposals))
with (corpus/'thresholds-1-to-10.csv').open('w', newline='') as out:
    writer = csv.DictWriter(out, fieldnames=rows[0])
    writer.writeheader()
    writer.writerows(rows)
for r in rows:
    print('{threshold} {eligible:,} {globally_unique:,} {unique_pct:.2f} {all_candidate_precision_pct:.2f} {proposal_precision_pct:.2f}'.format(**r))
