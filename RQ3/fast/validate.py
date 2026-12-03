"""Run from the experiment directory with a single warmed llama-server on loopback."""
import argparse
import csv
import gzip
import json
import time
import urllib.request
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument('model')
parser.add_argument('sample', type=Path)
args = parser.parse_args()
system = Path(__file__).with_name('prompt.txt').read_text()
rows = [json.loads(line) for line in gzip.open(args.sample, 'rt')]
url = 'http://127.0.0.1:18409/v1/chat/completions'

def validate(user):
    body = dict(messages=[dict(role='system', content=system), dict(role='user', content=user)],
                temperature=0, seed=42, max_tokens=384, stream=False, cache_prompt=False,
                chat_template_kwargs=dict(enable_thinking=False))
    req = urllib.request.Request(url, json.dumps(body).encode(), {'Content-Type':'application/json'})
    start = time.perf_counter()
    with urllib.request.urlopen(req, timeout=300) as response:
        result = json.load(response)
    elapsed = time.perf_counter() - start
    message = result['choices'][0]['message']
    if message.get('reasoning_content'):
        raise RuntimeError('Unexpected thinking output')
    return message['content'].strip(), elapsed

out = Path(args.model + '.csv')
fields = ['pair_id','outcome','seconds']
done = list(csv.DictReader(out.open())) if out.exists() else []
assert [r['pair_id'] for r in done] == [r['pair_id'] for r in rows[:len(done)]]
if len(done) < len(rows):
    validate(rows[0]['input'])
with out.open('a', buffering=1) as stream:
    writer = csv.DictWriter(stream, fieldnames=fields)
    if stream.tell() == 0:
        writer.writeheader()
    for row in rows[len(done):]:
        verdict, elapsed = validate(row['input'])
        if verdict not in ('T','F'):
            with Path(args.model + '-invalid.jsonl').open('a') as log:
                print(json.dumps(dict(pair_id=row['pair_id'],output=verdict)), file=log)
        if row['match']:
            outcome = 'TP' if verdict == 'T' else 'FN'
        else:
            outcome = 'FP' if verdict == 'T' else 'TN'
        writer.writerow(dict(pair_id=row['pair_id'],outcome=outcome,seconds=f'{elapsed:.6f}'))
