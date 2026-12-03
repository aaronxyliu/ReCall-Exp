"""Run the full obfuscated cohort; open transferred labels only after recovery."""
import csv
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
base = Path(__file__).resolve().parent
release = Path('/root/recall-dec2')
rq = release / 'ReCall Exp/RQ1'
spec = importlib.util.spec_from_file_location('released', rq/'reproduce.py')
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)
read = lambda path: json.loads(path.read_bytes())
index = read(base/'data/index.json')['subjects']
archives = {s['subject']:s for s in tool.MANIFEST['subjects']}
assert {s['subject'] for s in index} == set(archives) and len(index)==35
scores = []
for s in index:
    key = s['subject']
    dest = base/'results'/key
    dest.mkdir(exist_ok=True,parents=True)
    if not (dest/'evidence.tar.gz').exists():
        print('Starting',key,flush=True)
        with tempfile.TemporaryDirectory(dir=dest) as tmp:
            tmp = Path(tmp)
            archive = rq/archives[key]['archive']
            tool.verify(archive,archives[key]['sha256'])
            inp = tmp/'input'
            tool.extract(archive,inp)
            unit = base/'data'/key
            tool.verify(unit/'manifest.json',s['manifestSHA256'])
            assets = {a['url']+'#'+a['originalSHA256']:a for a in read(unit/'manifest.json')['assets']}
            manifest = read(inp/'bundle.json')
            assert {f['id'] for f in manifest['files']}==set(assets)
            for f in manifest['files']:
                a=assets[f['id']]
                src=unit/a['output']
                tool.verify(src,a['sha256'])
                tool.verify(Path(f['path']),a['originalSHA256'])
                shutil.copyfile(src,f['path'])
                f['id']=a['url']+'#'+a['sha256']
            (inp/'bundle.json').write_text(json.dumps(manifest))
            cmd=[release/'node-v24.15.0-linux-x64/bin/node','--max-old-space-size=32768','--import',base/'observe.mjs',base/'runtime/bin/recall.mjs','run','--source-manifest',inp/'source.json','--bundle-manifest',inp/'bundle.json','--out',tmp/'run','--config',base/'config.json']
            with (dest/'worker.log').open('w') as log:
                subprocess.run(cmd,env=dict(os.environ,RQ1_EVENTS=str(tmp/'events.jsonl')),stdout=log,stderr=subprocess.STDOUT,check=True)
            st=read(tmp/'run/status.json')
            assert st['status']=='fixed-point'
            tool.verify(unit/'relations.json',s['relationsSHA256'])
            def split(x):
                asset, pos=x.rsplit('@',1)
                return asset,tuple(map(int,pos.split('-')))
            expected={}
            for p in read(unit/'relations.json')['pairs']:
                a,t=split(p['source'])
                expected[split(p['bundled'])]=(p['library'],a.rsplit('#',1)[1],t)
            src,bun,rec=[read(tmp/'run'/(name+'.json')) for name in ('source','bundle','recovery')]
            hashes={u['id']:hashlib.sha256(u['code'].encode()).hexdigest() for u in src['units']}
            sk={f['id']:((f.get('library') or {}).get('name'),hashes[f['unit']],tuple(f.get('codeSpan',f['span']))) for f in src['functions']}
            bk={f['id']:(f['unit'],tuple(f.get('codeSpan',f['span']))) for f in bun['functions']}
            known=set(expected.values())
            assert len(expected)==s['transferredPairs'] and known<=set(sk.values()) and set(expected)<=set(bk.values())
            assert rec['configuration']['minFeatures']==1 and rec['modelDigests']['Mellum2.1-12B-A2.5B'].startswith('38bddfb1')
            pairs=[(sk[p['sourceId']],bk[p['bundleId']]) for p in rec['promotions']]
            correct=len({b for a,b in pairs if expected.get(b)==a})
            row=dict(subject=key,ground_truth=len(expected),correct=correct,matched_labeled_source=sum(a in known for a,b in pairs),matched_labeled_target=sum(b in expected for a,b in pairs),wall_seconds=st['elapsedMs']/1000)
            (tmp/'score.json').write_text(json.dumps(row,indent=2))
            subprocess.run(['tar','czf',dest/'evidence.partial','-C',tmp,'.'],check=True)
            subprocess.run(['gzip','-t',dest/'evidence.partial'],check=True)
            shutil.copyfile(tmp/'score.json',dest/'score.json')
            (dest/'evidence.partial').rename(dest/'evidence.tar.gz')
    row=read(dest/'score.json')
    scores.append(row)
    print(row,flush=True)
with (base/'results/repositories.csv').open('w') as f:
    writer=csv.DictWriter(f,fieldnames=list(scores[0]));writer.writeheader();writer.writerows(scores)
