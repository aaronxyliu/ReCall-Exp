"""Aggregate static scores. Run after prepare.py and run.py from ReCall Exp."""
from pathlib import Path
import csv,json,sys,collections,statistics
D=Path(__file__).resolve().parent
scratch=Path(sys.argv[1])
read=lambda p:json.loads(p.read_bytes())
def output(name,rows):
    with (D/name).open('w',newline='') as stream:
        w=csv.DictWriter(stream,fieldnames=rows[0],lineterminator='\n')
        w.writeheader()
        for r in rows:
            w.writerow({k:round(v,6) if isinstance(v,float) else v for k,v in r.items()})

def pct(n,d):
    return n*100/d if d else None

datasets={'qualified':(58128,29518,31215),'terser':(56333,9471,10733),
          'javascript-obfuscator':(51609,3267,4350),'js-confuser':(54233,715,1233)}
groups=['sibling','contains','call','other','argument-reference','callee-callback','binding-reference']
arms=['all','pog']+[p+g for g in groups for p in ('drop-','only-')]+['structural','semantic']
controls={(r['subject'],r['arm']):r for r in csv.DictReader(open('RQ3/sim-ablation/by-repository.csv')) if r['mode']=='static'}
results={}; checks=0; masks=collections.defaultdict(collections.Counter); jobs=read(scratch/'jobs.json')
elapsed=[]
for j in jobs:
    ds,sub=j['dataset'],j['subject']
    run=scratch/ds/sub
    o=read(run/'counts.json')
    assert [r['arm'] for r in o['rows']]==arms
    assert sum(o['masks'].values())==o['rows'][0]['ast']
    masks[ds].update({int(k):v for k,v in o['masks'].items()})
    elapsed.append(dict(dataset=ds,subject=sub,worker_seconds=read(run/'time.json')))
    for r in o['rows']:
        arm=r['arm']
        assert not (r['llm_calls'] or r['embeddings'])
        assert r['gt']==j['gt'] and r['correct']==r['pog']+r['ast']
        assert r['correct']<=r['reachable']<=r['gt']
        assert r['correct']<=r['assessed']<=r['accepted']
        assert r['lost']-r['gained']==o['rows'][0]['correct']-r['correct']
        if arm=='pog':
            assert r['ast_checks']==r['ast']==r['bundle_edges']==r['source_edges']==0
            assert r['correct']==r['reachable']
        if ds=='qualified' and arm in arms[:10]:
            ref=controls[sub,'no-llm' if arm=='all' else arm]
            for k in ('correct','assessed','accepted','gt','pog','ast','pog_assessed','ast_checks'):
                assert r[k]==int(ref[k]),(sub,arm,k,r[k],ref[k])
            checks+=1
        assert (ds,sub,arm) not in results
        results[ds,sub,arm]=r
assert checks==350 and len(results)==2520
summaries=[];effects=[];overlaps=[];subjects=[]
for ds,control in datasets.items():
    ids=sorted({r['subject'] for r in results.values() if r['dataset']==ds})
    assert len(ids)==35
    totals={}
    for arm in arms:
        rows=[results[ds,s,arm] for s in ids]
        v={k:sum(r[k] for r in rows) for k in rows[0] if k not in ('arm','dataset','subject')}
        assert (v['gt'],v['pog'],v['pog_assessed'])==control
        v['recovery_pct']=pct(v['correct'],v['gt'])
        v['precision_pct']=pct(v['correct'],v['assessed'])
        v['reachable_pct']=pct(v['reachable'],v['gt'])
        v['gain_over_pog_pp']=pct(v['ast'],v['gt'])
        totals[arm]=v
        base=totals['all']
        v['loss_pp']=pct(base['correct']-v['correct'],v['gt'])
        v['net_loss']=v['lost']-v['gained']
        v['net_loss_pct_of_all_ast']=pct(v['net_loss'],base['ast'])
        v['reach_loss_pp']=pct(base['reachable']-v['reachable'],v['gt'])
        summaries.append(dict(dataset=ds,arm=arm,**v))
        subjects.extend(rows)
    for g in groups:
        drop=totals['drop-'+g]; only=totals['only-'+g]
        diffs=[results[ds,s,'all']['correct']-results[ds,s,'drop-'+g]['correct'] for s in ids]
        pp=[pct(n,results[ds,s,'all']['gt']) for s,n in zip(ids,diffs)]
        effects.append(dict(dataset=ds,relation=g,drop_recovery=drop['recovery_pct'],drop_precision=drop['precision_pct'],
            loss_pp=drop['loss_pp'],net_loss=drop['net_loss'],lost=drop['lost'],gained=drop['gained'],
            net_loss_pct_of_all_ast=drop['net_loss_pct_of_all_ast'],only_recovery=only['recovery_pct'],
            only_precision=only['precision_pct'],only_ast=only['ast'],only_gain_pp=only['gain_over_pog_pp'],
            drop_reach_loss_pp=drop['reach_loss_pp'],only_reach_pct=only['reachable_pct'],
            repos_decreased=sum(v>0 for v in diffs),repos_tied=diffs.count(0),repos_increased=sum(v<0 for v in diffs),
            median_drop_pp=statistics.median(pp),max_drop_subject=ids[diffs.index(max(diffs))],max_drop_pairs=max(diffs),
            max_subject_share_pct=pct(max(diffs),drop['net_loss'])))
    for mask in range(16):
        bits=[g for i,g in enumerate(groups[:4]) if mask & (2**i)]
        overlaps.append(dict(dataset=ds,mask=mask,single_groups='+'.join(bits) or 'none',n_groups=len(bits),
            count=masks[ds][mask],pct_all_ast=pct(masks[ds][mask],base['ast'])))
    print(ds,'all',base['correct'],base['assessed'],base['gt'],'static R/P',round(base['recovery_pct'],3),round(base['precision_pct'],3),'additional AST',base['ast'])
    for g in groups[:4]:
        print(g,round(totals['drop-'+g]['loss_pp'],3),round(totals['only-'+g]['recovery_pct'],3))
output('pooled.csv',summaries)
output('effects.csv',effects)
output('by-repository.csv',subjects)
output('overlap.csv',overlaps)
output('worker-times.csv',elapsed)
print('Static RQ3 per-repository checks passed:',checks)
