"""Build the manuscript comparison from the five benchmarks and two archived sources."""
import csv
import gzip
import json
import tarfile
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parents[2]
RUN = PROJECT / 'results/rq1-min1-qwen38-4090'
OLD = PROJECT / 'RQ3/fast'

def recovery_row():
    by_subject = defaultdict(list)
    with gzip.open(ROOT.parent/'evaluation.jsonl.gz','rt') as stream:
        for pair in map(json.loads,stream):
            by_subject[pair['subject']].append(pair)
    counts, durations = Counter(), []
    for subject, pairs in by_subject.items():
        wanted = {p['rq1_response_id'] for p in pairs}
        responses = {}
        with tarfile.open(RUN/subject/'evidence.tar.gz','r|gz') as archive:
            for item in archive:
                if item.name.endswith('/run/recovery.json'):
                    trace = json.load(archive.extractfile(item))
                    assert trace['status']=='fixed-point'
                    for query in trace['queries']:
                        for check in query['checks']:
                            if check['validator']=='model':
                                r = check['response']
                                if r['response_id'] in wanted:
                                    responses[r['response_id']] = r
                    break
        assert set(responses)==wanted
        for p in pairs:
            r=responses[p['rq1_response_id']]
            token=r['message']['content'].strip()
            assert token in ('T','F') and (token=='T')==(p['rq1_verdict']=='accept')
            counts[('TP' if token=='T' else 'FN') if p['match'] else ('FP' if token=='T' else 'TN')]+=1
            assert r['total_duration']>0
            durations.append(r['total_duration']/1e9)
    assert counts=={'TP':6955,'FP':436,'TN':3262,'FN':96} and len(durations)==10749
    return dict(model='Qwen3.8-27B',pairs=len(durations),weight_GiB=16564259744/2**30,**counts,
                precision_pct=100*counts['TP']/(counts['TP']+counts['FP']),recall_pct=100*counts['TP']/(counts['TP']+counts['FN']),
                mean_seconds=sum(durations)/len(durations),source='RQ1 archived requests, per labeled location pair')

def main():
    with (ROOT/'summary.csv').open() as f:
        rows=[{**r,'source':'Five-model benchmark'} for r in csv.DictReader(f)]
    assert len(rows)==5 and all(int(r['pairs'])==10749 for r in rows)
    rows.append(recovery_row())
    rows.sort(key=lambda r:float(r['mean_seconds']))
    with (OLD/'summary.csv').open() as f:
        old=next(r for r in csv.DictReader(f) if r['model']=='gpt-6.2-sol-low')
    rows.append(dict(model='GPT-6.2-Sol (low)',pairs=old['pairs'],weight_GiB='',**{k:old[k] for k in ('TP','FP','TN','FN')},
                     precision_pct=100*float(old['precision']),recall_pct=100*float(old['recall']),
                     mean_seconds=float(old['seconds'])/int(old['pairs']),source='Previous Figure 5, hosted sample'))
    fields=['model','pairs','weight_GiB','TP','FP','TN','FN','precision_pct','recall_pct','mean_seconds','source']
    with (ROOT/'manuscript-figure-5.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'pdf.fonttype':42})
    fig,axes=plt.subplots(1,3,figsize=(11.6,4.25),sharey=True,gridspec_kw={'width_ratios':[1,1.15,1.6]})
    fig.subplots_adjust(left=.19,right=.98,top=.82,bottom=.19,wspace=.19)
    fig.text(.018,.96,'Local validators on 10,749 labeled pairs   ·   Hosted result on 3,617 earlier pairs',va='top',fontsize=13,weight='bold')
    names=[r['model'] for r in rows]
    axes[0].set_yticks(range(len(rows)),names)
    axes[0].set_ylim(len(rows)-.6,-.55)
    for ax,title in zip(axes,['Quantized weights','Mean latency per pair','Pair-level performance']):
        ax.set_title(title,loc='left',fontsize=11);ax.grid(axis='x',alpha=.2);ax.set_axisbelow(True)
        ax.spines[['top','left','right']].set_visible(False);ax.tick_params(length=0)
    a,b,c=axes
    a.set(xlim=(0,20),xlabel='GiB')
    b.set_xscale('log');b.set_xlim(.18,6.5);b.set_xticks([.2,.5,1,2,5],['0.2','0.5','1','2','5']);b.minorticks_off();b.set_xlabel('Seconds (log scale)')
    c.set_xlim(57,103);c.set_xticks([60,70,80,90,100],['60%','70%','80%','90%','100%'])
    for y,r in enumerate(rows):
        if r['weight_GiB']!='':
            v=float(r['weight_GiB']);a.barh(y,v,height=.32,color='#507684');a.annotate(f'{v:.1f}',(v,y),(4,0),textcoords='offset points',va='center')
        else:a.text(.4,y,'Unavailable',va='center',color='#506574')
        v=float(r['mean_seconds']);b.plot(v,y,'s',color='#507684');b.annotate(f'{v:.3f}',(v,y),(5,0),textcoords='offset points',va='center')
        for k,delta,marker,color,label in [('precision_pct',-.17,'o','#176389','Precision'),('recall_pct',.17,'D','#9e491a','Recall')]:
            v=float(r[k]);c.plot(v,y+delta,marker,color=color,label=label if y==0 else None)
            c.annotate(f'{v:.1f}',(v,y+delta),(-5 if v>94 else 5,0),textcoords='offset points',ha='right' if v>94 else 'left',va='center',fontsize=9,color=color)
    c.legend(loc='upper center',bbox_to_anchor=(.5,-.1),ncol=2,frameon=False)
    fig.savefig(ROOT/'manuscript-figure-5.pdf')
if __name__=='__main__':main()
