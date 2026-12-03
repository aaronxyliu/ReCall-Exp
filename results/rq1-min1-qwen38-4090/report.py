"""Build Tables 4 and 5 from fresh completed subject archives and released labels."""
import csv
import hashlib
import json
import sys
import tarfile
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(sys.argv[2]).resolve() if len(sys.argv)>2 else Path(__file__).resolve().parent
DATA = Path(sys.argv[1]).resolve()
read = lambda file: json.loads(file.read_bytes())
def counts(folder, entry):
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        required = {'source.json','bundle.json','recovery.json','anchors.json','status.json','events.jsonl','score.json'}
        paths = {('./'+name if name in ('events.jsonl','score.json') else './run/'+name):name for name in required}
        with tarfile.open(folder/'evidence.tar.gz','r|gz') as tar:
            for item in tar:
                if item.name in paths:
                    import shutil
                    with (temp/paths[item.name]).open('wb') as out:
                        shutil.copyfileobj(tar.extractfile(item),out)
        source,bundle,rec,anchors,status,score = [read(temp/(key+'.json')) for key in ('source','bundle','recovery','anchors','status','score')]
        assert status['status']==rec['status']=='fixed-point'
        assert rec['configuration']['minFeatures']==1 and rec['configuration']['topK']==3
        assert rec['modelDigests']['qwen3.8-27b']=='1bce504dfecd84153666928a41d8a66706f0158d3a317bc5196b72819d7dc529'
        hashes={u['id']:hashlib.sha256(u['code'].encode()).hexdigest() for u in source['units']}
        sk={f['id']:((f.get('library') or {}).get('name'),hashes[f['unit']],tuple(f.get('codeSpan',f['span']))) for f in source['functions']}
        bk={f['id']:(f['unit'],tuple(f.get('codeSpan',f['span']))) for f in bundle['functions']}
        def split(identity):
            asset,span=identity.rsplit('@',1)
            return asset,tuple(map(int,span.split('-')))
        truth={}
        for p in read(DATA/entry['records'])['pairs']:
            asset,span=split(p['source'])
            truth[split(p['bundled'])]=(p['library'],asset.rsplit('#',1)[1],span)
        known=set(truth.values())
        assert known<=set(sk.values()) and set(truth)<=set(bk.values())
        def label(s,b):
            return None if bk[b] not in truth else sk[s]==truth[bk[b]]
        c=Counter(gt=len(truth),repos=1,libs=len(entry['selectedLibraries']),wall_ms=status['elapsedMs'])
        eligible={sk[f['id']] for f in source['functions'] if f['pogHash'] and f['propertyOperations']>=1}
        c['pog_checked']=sum(1 for f in bundle['functions'] if f['pogHash'] and f['propertyOperations']>=1 and truth.get(bk[f['id']]) in eligible)
        for p in rec['promotions']:
            k={'pog-anchor':'pog','ast-recovered':'ast','model-recovered':'validation'}[p['kind']]
            s,b=p['sourceId'],p['bundleId']
            z=label(s,b)
            for stage in (k,'overall'):
                c[stage+'_accepted']+=1
                c[stage+'_assessed']+=int(z is not None)
                c[stage+'_correct']+=int(z is True)
                c[stage+'_matched_source']+=int(sk[s] in known)
        assert c['overall_correct']==score['correctTargets'] and c['gt']==score['denominator']
        c['pog_TP']=c['pog_correct']
        c['pog_FP']=c['pog_assessed']-c['pog_TP']
        c['pog_FN']=c['pog_checked']-c['pog_TP']
        distinct={'ast':{},'validation':{}}
        with (temp/'events.jsonl').open() as infile:
            for line in infile:
                e=json.loads(line)
                k=e['kind']
                if k=='stage':
                    c['stage_'+e['name']+'_ms']+=e['ms']
                    continue
                c[k+'_events']+=1
                c[k+'_ms']+=e['ms']
                s=e['sourceId']
                if k=='ranking':
                    c['embedding_ms']+=e['embeddingMs']
                    if sk[s] in known:
                        hit=any(label(s,item['id']) is True for item in e['ranked'][:3])
                        c['ranking_TP' if hit else 'ranking_FN']+=1
                elif k=='ast' or e['verdict'] in ('accept','reject'):
                    key=s,e['bundleId']
                    pos=e['matched'] if k=='ast' else e['verdict']=='accept'
                    distinct[k][key]=distinct[k].get(key,False) or pos
                else:
                    c['invalid_validation']+=1
        assert c['ast_events']==rec['stats']['astPreRankingChecks']
        for k,checks in distinct.items():
            for (s,b),pos in checks.items():
                z=label(s,b)
                bucket='unassessed' if z is None else ('TP' if pos else 'FN') if z else ('FP' if pos else 'TN')
                c[k+'_'+bucket]+=1
        responses={r['response_id']:r for q in rec['queries'] for check in q['checks'] if check['validator']=='model' for r in [check['response']]}
        assert len(responses)==rec['stats']['model']['validationRequests']
        c['physical_validation_requests']=len(responses)
        c['validation_compute_ms']=sum(r['prompt_eval_duration']+r['eval_duration'] for r in responses.values())/1e6
        c['pog_ms']=c['stage_anchors_ms']
        return c

def write_csv(name,rows):
    path=ROOT/name
    tmp=path.with_suffix('.tmp')
    with tmp.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)
def pct(n,d):return round(100*n/d,4) if d else None
def main():
    groups=defaultdict(Counter)
    for entry in read(DATA/'index.json')['subjects']:
        folder=ROOT/entry['subject']
        if not (folder/'evidence.tar.gz').exists():continue
        file=folder/'table-counts.json'
        if not file.exists():
            tmp=file.with_suffix('.tmp')
            tmp.write_text(json.dumps(counts(folder,entry),indent=2))
            tmp.replace(file)
        row=read(file)
        groups[entry['subject'].split('/')[0]].update(row)
        groups['Overall'].update(row)
    if not groups:return
    for denominator,name in [('matched_source','table4.csv'),('assessed','table4-manuscript-scoring.csv')]:
        rows=[]
        for group,c in sorted(groups.items(),key=lambda x:(x[0]=='Overall',x[0])):
            rows.append(dict(group=group,repositories=c['repos'],libraries=c['libs'],ground_truth=c['gt'],correct=c['overall_correct'],initial_anchor_pct=pct(c['pog_correct'],c['gt']),**{s+'_precision_pct':pct(c[s+'_correct'],c[s+'_'+denominator]) for s in ['pog','ast','validation','overall']},recovery_pct=pct(c['overall_correct'],c['gt']),total_seconds=c['wall_ms']/1000,minutes_per_library=c['wall_ms']/60000/c['libs']))
        write_csv(name,rows)
    rows=[]
    c=groups['Overall']
    for k in ('pog','ast','ranking','validation'):
        tp,fp,fn,tn=[c[k+'_'+m] for m in ('TP','FP','FN','TN')]
        ms=c['validation_compute_ms'] if k=='validation' else c[k+'_ms']
        if k=='ranking':
            ms+=c['embedding_ms']
        rows.append(dict(stage=k,TP=tp,FP=None if k=='ranking' else fp,FN=fn,TN=tn if k in ('ast','validation') else None,precision_pct=None if k=='ranking' else pct(tp,tp+fp),recall_pct=pct(tp,tp+fn),seconds=ms/1000,wall_pct=pct(ms,c['wall_ms'])))
    write_csv('table5.csv',rows)
if __name__=='__main__':main()
