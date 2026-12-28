"""Summarize overlap and leave-one-repository-out sensitivity from exported raw counts."""
from pathlib import Path
import csv
from collections import defaultdict
D=Path(__file__).resolve().parent
def read(name):
    with (D/name).open() as f: return list(csv.DictReader(f))
def write(name,rows):
    with (D/name).open('w',newline='') as f:
        w=csv.DictWriter(f,rows[0],lineterminator='\n')
        w.writeheader()
        for r in rows:
            w.writerow({k:round(v,6) if isinstance(v,float) else v for k,v in r.items()})
def ratio(n,d):return 100*n/d if d else None
data=defaultdict(lambda:defaultdict(dict))
for r in read('by-repository.csv'):
    data[r['dataset']][r['subject']][r['arm']]={k:int(v) for k,v in r.items() if k not in ('dataset','subject','arm','loop_ms')}
masks=read('overlap.csv')
robust=[]; coverage=[]; grouped=[]
for ds,repos in data.items():
    def total(arm,k): return sum(row[arm][k] for row in repos.values())
    gt=total('all','gt')
    correct=total('all','correct')
    ast=total('all','ast')
    pog=total('all','pog')
    assert ast==correct-pog
    missing=sum(int(r['count']) for r in masks if r['dataset']==ds and int(r['n_groups'])==0)
    single=sum(int(r['count']) for r in masks if r['dataset']==ds and int(r['n_groups'])==1)
    counts=[i['all']['ast']-i['pog']['ast'] for i in repos.values()]
    coverage.append(dict(dataset=ds,gt=gt,pog_correct=pog,all_ast=ast,all_correct=correct,
      repositories_with_static_gain=sum(n>0 for n in counts),
      multigroup_only=missing,multigroup_only_pct=ratio(missing,ast),
      one_group_sufficient=single,at_least_two_alternatives=ast-missing-single,
      at_least_two_alternatives_pct=ratio(ast-missing-single,ast),
      all_reachable=total('all','reachable'),unmatched_reachable=total('all','reachable')-correct,
      ast_correct_pct_of_reachable_beyond_pog=ratio(ast,total('all','reachable')-pog)))
    for group in ['sibling','contains','call','other','argument-reference','callee-callback','binding-reference','all-semantic','all-structural']:
        arm={'all-semantic':'structural','all-structural':'semantic'}.get(group,'drop-'+group)
        delta=correct-total(arm,'correct')
        losses=[]; rel=[]
        for i in repos.values():
            d=i['all']['correct']-i[arm]['correct']
            losses.append(ratio(delta-d,gt-i['all']['gt']))
            rel.append(ratio(delta-d,ast-i['all']['ast']))
        robust.append(dict(dataset=ds,relation=group,loss_pp=ratio(delta,gt),min_without_one_repo_pp=min(losses),
          max_without_one_repo_pp=max(losses),net_loss_pct_of_all_ast=ratio(delta,ast),
          min_without_one_repo_pct_of_ast=min(rel),max_without_one_repo_pct_of_ast=max(rel)))
        for bundler in sorted(set(s.split('/')[0] for s in repos)):
            rows=[r for s,r in repos.items() if s.startswith(bundler+'/')]
            n=sum(i['all']['gt'] for i in rows)
            a=sum(i['all']['ast'] for i in rows)
            lost=sum(i['all']['correct']-i[arm]['correct'] for i in rows)
            grouped.append(dict(dataset=ds,bundler=bundler,relation=group,repos=len(rows),gt=n,
                                all_ast=a,net_loss=lost,loss_pp=ratio(lost,n),net_loss_pct_of_all_ast=ratio(lost,a)))
write('sensitivity.csv',robust)
write('diagnostics.csv',coverage)
write('by-bundler.csv',grouped)
