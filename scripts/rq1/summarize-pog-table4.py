"""Aggregate the fixed-point threshold simulations using Table 4 denominators."""
import csv
import json
from pathlib import Path

root = Path(__file__).resolve().parents[2]
out = root / 'results/pog-table4-simulation'
read = lambda path: json.loads(path.read_text())
baseline = read(root / 'manuscript/data/rq1-bundler-breakdown.json')
timing = {r['subject']: r for r in read(root / 'results/qwen-time-audit-2026-11-15/summary.json')['rows']}
groups = dict(webpack='Webpack', vite='Vite', esbuild='esbuild', rollup='Rollup',
              turbopack='Turbopack', parcel='Parcel', bun='Bun')
records = []
for reference in baseline['subjects']:
    subject = reference['subject']
    rows = read(out / (subject + '.json'))
    control, *variants = rows
    assert [r['threshold'] for r in rows] == [10, 1, 2, 3]
    assert control['calls']['oracle'] == 0
    audit = timing[subject]
    service = sum(audit[phase]['total_duration'] for phase in ('original', 'revised')) - reference['estimatedQueueSeconds']
    fixed = reference['processSeconds'] - service
    assert fixed >= 0 and service >= 0
    for r in rows:
        assert r['subject'] == subject
        assert r['score']['denominator'] == reference['stages']['Overall']['denominator']
        assert sum(v['accept'] for v in r['stages'].values()) == r['score']['correct']
        assert sum(v['accept']+v['reject'] for v in r['stages'].values()) == r['score']['assessedPredictions']
        for stage, kind in [('POG','pog-anchor'),('AST','ast-recovered'),('Validation','model-recovered')]:
            stage_counts = control['stages'].get(kind, {})
            historical = reference['stages'][stage]
            assert stage_counts.get('accept',0) == historical['correct']
            assert stage_counts.get('total',0) == historical['promotions']
        unique = control['distinctValidationPairs']
        # A control with zero requests supplies no subject-specific service rate.
        if not unique:
            assert r['distinctValidationPairs'] == 0 and service == 0
        per_pair = service/unique if unique else 0
        r['projectedSeconds'] = fixed + per_pair*r['distinctValidationPairs']
        records.append(r)
assert len(records) == 140
prior = read(root / 'results/pog-size-threshold-1-all35-2026-11-23/summary.json')['thresholds']['1']['initial']
for field, archived in [('total','total'), ('accept','correct'), ('reject','wrong')]:
    assert sum(r['stages'].get('pog-anchor',{}).get(field,0) for r in records if r['threshold']==1) == prior[archived]

def aggregate(rows, libraries):
    def count(kind, field):
        return sum(r['stages'].get(kind,{}).get(field,0) for r in rows)
    gt = sum(r['score']['denominator'] for r in rows)
    correct = sum(r['score']['correct'] for r in rows)
    assessed = sum(r['score']['assessedPredictions'] for r in rows)
    def pct(n,d):
        return round(100*n/d,2) if d else None
    cells = {'anchor_pct':pct(count('pog-anchor','total'),gt)}
    for name, kind in [('pog','pog-anchor'),('ast','ast-recovered'),('model','model-recovered')]:
        tp = count(kind,'accept')
        cells[name+'_precision'] = pct(tp,tp+count(kind,'reject'))
    seconds = sum(r['projectedSeconds'] for r in rows)
    hours, rest = divmod(round(seconds),3600)
    minutes, sec = divmod(rest,60)
    return dict(**cells, overall_precision=pct(correct,assessed), recovery_pct=pct(correct,gt),
                projected_time=f'{hours:02}:{minutes:02}:{sec:02}', projected_min_per_lib=round(seconds/60/libraries,2),
                correct=correct, assessed=assessed, targets=gt, libraries=libraries,
                recorded_calls=sum(r['calls']['recorded'] for r in rows), oracle_calls=sum(r['calls']['oracle'] for r in rows),
                distinct_validation_pairs=sum(r['distinctValidationPairs'] for r in rows))
table = []
for t in [1,2,3,10]:
    for g in [*groups,'Overall']:
        rows = [r for r in records if r['threshold']==t and (g=='Overall' or r['subject'].split('/')[0]==g)]
        libs = baseline['total']['libraries'] if g=='Overall' else baseline['byBundler'][g]['libraries']
        table.append(dict(threshold=t,group=groups.get(g,g),**aggregate(rows,libs)))
with (out/'table4.csv').open('w') as f:
    writer = csv.DictWriter(f,fieldnames=table[0])
    writer.writeheader()
    writer.writerows(table)
report = ['# POG size sensitivity on the Table 4 cohort','',
    '35 repositories, 58,128 ground-truth pairs and 282 repository–library instances. Each threshold is an inclusive minimum on own-body property operations for both endpoints. Each run rebuilds POG anchors, reruns source-first graph exploration, AST matching and top-three embedding ranking to a fixed point, and enforces one-to-one admission. The archived inventories, graphs and recovery settings are shared. Threshold 10 reproduces every archived final promotion, including its stage, in each repository.',
    '', 'For validation we reused the recorded verdict for the same source and bundle IDs, preferring the final rechecked trace. For a previously unseen pair, the simulation accepts exact ground-truth matches and rejects incorrect and unassessed pairs. Model precision and downstream outcomes therefore depend on this substitution. Archived decisions include the original ground-truth-guided rechecks. Missing embedding vectors use the locally served Qwen embedding model with the archived model digest.',
    '', 'Initial anchor share counts all admitted anchors divided by ground-truth pairs. Precision excludes unassessed outputs. Recovery counts correctly recovered targets divided by all ground-truth pairs. Percentages aggregate raw counts across repositories.',
    '', 'Time is a workload projection on the original Table 4 hardware. Within each repository we hold baseline non-chat time fixed and scale queue-adjusted chat service time by the ratio of distinct validation pairs to the threshold-10 control. This assumes similar average request duration, prompt recheck overhead and caching across thresholds. The single repository with zero baseline requests also made zero requests at thresholds 1–3. Graph and AST work can also vary. Per-library time divides the projected total by the Table 4 library count. Measured local recovery-loop wall times are available in the repository JSON files and include cache effects and concurrent execution.','']
for t in [1,2,3,10]:
    report += [f'## Threshold {t}','','| Group | Initial anchor % | POG precision % | AST precision % | Model precision % | Overall precision % | Recovery % | Projected h:mm:ss | Min/library | Oracle calls / validation calls |',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for r in [r for r in table if r['threshold']==t]:
        values = [r['group'],*[f'{r[k]:.2f}' if r[k] is not None else '—' for k in ['anchor_pct','pog_precision','ast_precision','model_precision','overall_precision','recovery_pct']],r['projected_time'],f"{r['projected_min_per_lib']:.2f}",f"{r['oracle_calls']:,} / {r['oracle_calls']+r['recorded_calls']:,}"]
        report.append('| '+' | '.join(values)+' |')
    report.append('')
interim = read(out/'interim-18-subjects.json')
repo_libraries = read(root/'manuscript/data/rq1-repository-breakdown.json')
libraries = sum(r['libraries'] for r in repo_libraries if r['subject'] in interim)
assert len(set(interim)) == 18 and libraries == 118
with (out/'interim-18.csv').open('w') as f:
    writer = csv.DictWriter(f,fieldnames=table[0])
    writer.writeheader()
    for t in [1,2,3,10]:
        rows = [r for r in records if r['threshold']==t and r['subject'] in interim]
        assert len(rows)==18
        writer.writerow(dict(threshold=t,group='First 18 completed',**aggregate(rows,libraries)))
report += ['## Reproduction', '', 'From the ReCall Exp directory, with the frozen RQ1 archives and local Ollama embedding model available:', '', '```sh',
           "jq -r '.subjects[].subject' RQ1/manifest.json | xargs -n 1 node scripts/rq1/simulate-pog-table4.mjs",
           'python3 scripts/rq1/summarize-pog-table4.py','```','']
(out/'RESULTS.md').write_text('\n'.join(report))
print(*(r for r in table if r['group']=='Overall'),sep='\n')
