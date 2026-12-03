"""Write a deterministic one-fifth subset of the current labeled Fig. 5 pairs."""
import gzip
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent
dataset = root.parent / 'source-matching-pairs'
manifest = json.loads((dataset / 'manifest.json').read_text())
assert manifest['evaluation'] == 'full'
with gzip.open(dataset / 'evaluation.jsonl.gz', 'rt') as stream:
    pairs = [json.loads(line) for line in stream]
assert len(pairs) == len({p['pair_id'] for p in pairs}) == 10749
seed = manifest['ordering_seed']
pairs.sort(key=lambda p: hashlib.sha256((seed + '\n' + p['pair_id']).encode()).digest())
subset = pairs[:len(pairs) // 5]
with (root / 'current-one-fifth.jsonl.gz').open('wb') as raw:
    with gzip.GzipFile(filename='', fileobj=raw, mode='wb', mtime=0) as output:
        for row in subset:
            output.write((json.dumps(row, ensure_ascii=False) + '\n').encode())
print(len(subset), 'pairs,', sum(p['match'] for p in subset), 'matches')
