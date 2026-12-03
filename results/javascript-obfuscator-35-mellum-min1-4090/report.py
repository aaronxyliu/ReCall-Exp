"""Pool completed scores, after verifying coverage against the dataset index."""
import csv
import json
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
folder = Path(__file__).resolve().parent
parser.add_argument('--results', type=Path, default=folder)
parser.add_argument('--index', type=Path, default=folder.parents[2]/'ReCall Dataset/javascript-obfuscator-dataset/index.json' if len(folder.parents)>2 else folder/'data/index.json')
args = parser.parse_args()
root = args.results
index = json.loads(args.index.read_text())
expected = {r['subject']: r['transferredPairs'] for r in index['subjects']}
with (root/'repositories.csv').open() as stream:
    rows = list(csv.DictReader(stream))
assert len(rows) == len(expected) and {r['subject'] for r in rows} == expected.keys()
for row in rows:
    assert int(row['ground_truth']) == expected[row['subject']]
    assert (root/row['subject']/'evidence.tar.gz').is_file()
def total(field):
    return sum(int(row[field]) for row in rows)
correct = total('correct')
summary = {'repositories': len(rows), 'correct': correct, 'ground_truth': total('ground_truth'),
           'matched_labeled_source': total('matched_labeled_source'),
           'matched_labeled_target': total('matched_labeled_target'),
           'seconds': sum(float(row['wall_seconds']) for row in rows)}
for key, denominator in [('recovery','ground_truth'),('matched_source_precision','matched_labeled_source'),
                         ('assessed_target_precision','matched_labeled_target')]:
    summary[key] = correct / summary[denominator]
(root/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary,indent=2))
