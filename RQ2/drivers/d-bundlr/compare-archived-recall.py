"""Re-score archived ReCall mappings on the D-Bundlr eligibility subset."""

import argparse
from collections import Counter
from pathlib import Path
import json,runpy,subprocess,tempfile

def read(path):
    return json.loads(path.read_bytes())

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("output", type=Path)
args = parser.parse_args()
cwd=Path(__file__).resolve().parents[2]
baseline=cwd/'Baseline'
dataset=cwd/'ReCall Dataset/qualified-dataset'
exp=cwd/'ReCall Exp/RQ1'
db=args.output.resolve()
jina=baseline/'runs/jina-0.5b-2026-11-17/predictions'
reproduction=runpy.run_path(str(exp/'reproduce.py'))
archives={r['subject']:r for r in reproduction['MANIFEST']['subjects']}
counts=Counter()
eligible_counts=Counter()
for entry in read(dataset/'index.json')['subjects']:
    subject=entry['subject']
    if not subject.startswith('webpack/'):continue
    manifest=read(baseline/'standalone-v2/subjects'/subject/'input/source.json')['files']
    libs={r['id']:r['library']['name'] for r in manifest}
    receipt=read(baseline/'evaluation'/subject/'receipt.json')['files']
    labels=read(db/'subjects'/subject/'source-labels.json')['labelsToRows']
    source=read(jina/subject/'source.json')['functions']
    bundle=read(jina/subject/'bundle.json')['functions']
    def key(fn):
        unit=fn['unit']
        start,end=fn['span']
        return libs[unit],f'{receipt[unit]["originalSHA256"]}@{start}-{end}'
    source_eligible={key(source[rows[0]]) for rows in labels.values() if len(set(rows))==1}
    bundle_available={f'{f["unit"]}@{f["span"][0]}-{f["span"][1]}' for f in bundle}
    truth=read(dataset/entry['records'])['pairs']
    oracle={p['bundled']:(p['library'], p['source'].rsplit('#',1)[1]) for p in truth}
    eligible={t for t,s in oracle.items() if t in bundle_available and s in source_eligible}
    result=exp/'final-results'/subject
    prediction=result/'recovered-functions.json'
    matches=read(prediction)['functions']
    archive=archives[subject]
    archive_path=exp/archive['archive']
    reproduction['verify'](archive_path,archive['sha256'])
    reproduction['verify'](dataset/entry['records'],archive['recordsSHA256'])
    with tempfile.TemporaryDirectory() as tmp:
        extracted=Path(tmp).resolve()/'input'
        reproduction['extract'](archive_path,extracted)
        endpoint=json.loads(subprocess.check_output(['node','--max-old-space-size=8192',str(Path(__file__).with_name('archived-recall-endpoints.mjs')),str(extracted),str(prediction)], cwd=cwd))
    repo=Counter(groundTruth=len(oracle))
    sub=Counter(groundTruth=len(eligible))
    for row in matches:
        bundled=endpoint['bundle'][row['bundle']['id']]
        if bundled not in oracle:continue
        expected=oracle[bundled]
        actual=tuple(endpoint['source'][row['source']['id']])
        for total in [repo,sub] if bundled in eligible else [repo]:
            total['assessed']+=1
            total['correct']+=actual==expected
            total['crossLibrary']+=actual[0]!=expected[0]
    official=read(result/'score.json')['updated']
    assert [repo['groundTruth'],repo['correct'],repo['assessed']]==[official['denominator'],official['correct'],official['assessedPredictions']]
    counts.update(repo)
    eligible_counts.update(sub)
    print(subject, dict(sub),flush=True)
assert counts['groundTruth']==19055 and eligible_counts['groundTruth']==316
write={'protocol':'Archived final RQ1 predictions scored on the same Webpack benchmark and D-Bundlr-eligible targets. RQ1 used collection-aligned references and ground-truth-guided revalidation. This is a descriptive rescore.', 'webpack':dict(counts),'eligible':dict(eligible_counts)}
(db/'archived-recall-shared-subset.json').write_text(json.dumps(write,indent=2)+'\n')
print(write)
