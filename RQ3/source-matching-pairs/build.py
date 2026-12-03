"""Recover each distinct location pair, its exact input, and its independent label."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parent
SEED = 'recall-func-pair-v1-seed-42'
def digest(data):
    return hashlib.sha256(data).hexdigest()
def file_digest(path):
    with path.open('rb') as f:
        h=hashlib.sha256()
        for block in iter(lambda:f.read(1<<20),b''):h.update(block)
        return h.hexdigest()
def compact(obj):
    return json.dumps(obj,separators=(',',':'),ensure_ascii=False)
def split(key):
    asset,span=key.rsplit('@',1)
    return asset,tuple(map(int,span.split('-')))
def subject_records(evidence,labels,entry,prompt):
    sid=entry['subject']
    cache={}
    files={}
    with tarfile.open(evidence,'r|gz') as archive:
        for member in archive:
            name=member.name.removeprefix('./')
            if name in ('run/recovery.json','run/bundle.json','run/source.json','score.json'):
                files[Path(name).stem]=json.load(archive.extractfile(member))
            elif name.startswith('run/model-cache/chat/') and name.endswith('.json'):
                call=json.load(archive.extractfile(member))
                assert call['request']['model']=='qwen3.8-27b'
                system,user=call['request']['messages']
                assert system=={'role':'system','content':prompt} and user['role']=='user'
                response=call['response']
                rid=response['response_id']
                assert rid not in cache
                cache[rid]=(user['content'],response['message']['content'])
    result=files['recovery']
    assert result['status']=='fixed-point' and result['configuration']['minFeatures']==1
    truth={}
    for p in json.loads(labels.read_bytes())['pairs']:
        asset,span=split(p['source'])
        truth[split(p['bundled'])]=(p['library'],asset.rsplit('#',1)[1],span)
    assert len(truth)==files['score']['denominator']
    sources=files['source']
    hashes={u['id']:digest(u['code'].encode()) for u in sources['units']}
    src={f['id']:f for f in sources['functions']}
    bun={f['id']:f for f in files['bundle']['functions']}
    records={};used=set();checks=0
    for q in result['queries']:
        for c in q['checks']:
            if c['validator']!='model':continue
            checks+=1
            source_id,bundle_id=c['sourceId'],q['bundleId']
            pair=digest(compact([sid,source_id,bundle_id]).encode())
            rid=c['response']['response_id']
            exact,answer=cache[rid]
            assert answer==c['response']['message']['content']
            used.add(rid)
            if pair in records:
                row=records[pair]
                assert row['input']==exact and row['rq1_verdict']==c['verdict']
                row['checks']+=1
                continue
            s,b=src[source_id],bun[bundle_id]
            bodies=json.loads(exact)
            assert bodies['source_function']==s['code'] and bodies['bundled_function']==b['code']
            assert isinstance(bodies['minified_source_function'],str)
            target=b['unit'],tuple(b.get('codeSpan',b['span']))
            original=(s.get('library') or {}).get('name'),hashes[s['unit']],tuple(s.get('codeSpan',s['span']))
            match=(truth[target]==original) if target in truth else None
            records[pair]=dict(pair_id=pair,subject=sid,source_id=source_id,bundle_id=bundle_id,match=match,input=exact,
                               checks=1,rq1_verdict=c['verdict'],rq1_response_id=rid)
    assert used==set(cache) and len(cache)==result['stats']['model']['validationRequests']
    return records.values(),dict(subject=sid,checks=checks,requests=len(cache),pairs=len(records),
                                 evidence_sha256=file_digest(evidence),ground_truth_sha256=file_digest(labels))
def write_rows(name,rows):
    p=ROOT/name
    tmp=p.with_suffix('.partial')
    with tmp.open('wb') as file, gzip.GzipFile(filename='',fileobj=file,mode='wb',mtime=0) as stream:
        for row in rows:stream.write((compact(row)+'\n').encode())
    tmp.replace(p)
    return dict(file=name,rows=len(rows),matches=sum(r['match'] is True for r in rows),
                nonmatches=sum(r['match'] is False for r in rows),unassessed=sum(r['match'] is None for r in rows),sha256=file_digest(p))
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence',type=Path)
    parser.add_argument('qualified_dataset',type=Path)
    parser.add_argument('--evaluation',choices=['full','one-fifth'],required=True)
    args=parser.parse_args()
    subjects=json.loads((args.qualified_dataset/'index.json').read_bytes())['subjects']
    assert len(subjects)==35
    prompt=(ROOT/'validation/prompt.txt').read_text()
    all_rows=[]; stats=[]
    for entry in subjects:
        key=entry['subject']
        rows,summary=subject_records(args.evidence/key/'evidence.tar.gz',args.qualified_dataset/entry['records'],entry,prompt)
        all_rows.extend(rows);stats.append(summary)
    assert len({r['pair_id'] for r in all_rows})==len(all_rows)
    labeled=[r for r in all_rows if r['match'] is not None]
    ordered=sorted(labeled,key=lambda r:digest((SEED+'\n'+r['pair_id']).encode()))
    if args.evaluation=='one-fifth':ordered=ordered[:len(ordered)//5]
    files=[write_rows('pairs.jsonl.gz',all_rows),write_rows('evaluation.jsonl.gz',ordered)]
    manifest=dict(name='Source Matching Pair Dataset',source='RQ1 minFeatures=1 / Qwen3.8-27B / RTX 4090',subjects=stats,
                  model_checks=sum(r['checks'] for r in stats),distinct_model_requests=sum(r['requests'] for r in stats),
                  evaluation=args.evaluation,ordering_seed=SEED,system_prompt_sha256=digest(prompt.encode()),files=files)
    (ROOT/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps(files),flush=True)
if __name__=='__main__':main()
