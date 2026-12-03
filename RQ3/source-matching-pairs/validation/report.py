"""Validate paired results, compute Figure 5 metrics, and draw the local comparison."""
import csv
import gzip
import json
from collections import Counter
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

ROOT=Path(__file__).resolve().parent
names={'mellum':'Mellum2.1-12B-A2.5B','gemma':'Gemma 4 26B-A4B-IT','gemma-4-E4B-it':'Gemma 4 E4B-IT','Qwen3.5-4B':'Qwen3.5-4B','Qwen3.5-9B':'Qwen3.5-9B'}
def main():
    with gzip.open(ROOT.parent/'evaluation.jsonl.gz','rt') as f:
        truth={r['pair_id']:r['match'] for r in map(json.loads,f)}
    rows=[]
    for key,name in names.items():
        with (ROOT/(key+'.csv')).open() as f:predictions=list(csv.DictReader(f))
        assert [r['pair_id'] for r in predictions]==list(truth)
        for r in predictions:
            assert float(r['seconds'])>0
            positive=r['verdict']=='T'
            expected=('TP' if positive else 'FN') if truth[r['pair_id']] else ('FP' if positive else 'TN')
            assert expected==r['outcome']
        c=Counter(r['outcome'] for r in predictions)
        seconds=sum(float(r['seconds']) for r in predictions)
        weight=json.loads((ROOT/(key+'.deployment.json')).read_bytes())['bytes']
        rows.append(dict(model=name,pairs=len(truth),weight_GiB=weight/2**30,TP=c['TP'],FP=c['FP'],TN=c['TN'],FN=c['FN'],
                         invalid=sum(r['verdict']=='INVALID' for r in predictions),precision_pct=100*c['TP']/(c['TP']+c['FP']),
                         recall_pct=100*c['TP']/(c['TP']+c['FN']),total_seconds=seconds,mean_seconds=seconds/len(truth)))
    rows.sort(key=lambda r:r['mean_seconds'])
    with (ROOT/'summary.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'pdf.fonttype':42})
    fig,axes=plt.subplots(1,3,figsize=(11.8,4.2),sharey=True,gridspec_kw={'width_ratios':[1,1.05,1.45]})
    fig.subplots_adjust(left=.2,right=.98,top=.76,bottom=.19,wspace=.18)
    fig.suptitle('Source Matching Pair Dataset',x=.025,y=.99,ha='left',fontsize=17,weight='bold')
    fig.text(.026,.862,f'{len(truth):,} labeled pairs  ·  Five validators  ·  One RTX 4090',color='#506574')
    for ax,title in zip(axes,('Quantized weights','Validation time','Pair-level performance')):
        ax.set_title(title,loc='left',fontsize=12);ax.spines[['top','left','right']].set_visible(False)
        ax.grid(axis='x',alpha=.22);ax.set_axisbelow(True);ax.tick_params(length=0)
    axes[0].set_yticks(range(5),[r['model'] for r in rows]);axes[0].invert_yaxis()
    for ax,field,unit,order in ((axes[0],'weight_GiB','GiB',1),(axes[1],'mean_seconds','Seconds per pair',3)):
        values=[r[field] for r in rows]
        bars=ax.barh(range(5),values,height=.34,color='#507684')
        ax.bar_label(bars,labels=[f'{v:.{order}f}' for v in values],padding=4)
        ax.set_xlim(0,max(values)*1.32);ax.set_xlabel(unit)
    ax=axes[2];low=min(r[k] for r in rows for k in ('precision_pct','recall_pct'))
    ax.set_xlim(max(0,int(low//5)*5-5),102);ax.xaxis.set_major_formatter(PercentFormatter(100,decimals=0))
    for field,color,off,label,marker in [('precision_pct','#176389',-.16,'Precision','o'),('recall_pct','#9e491a',.16,'Recall','D')]:
        for i,r in enumerate(rows):
            v=r[field];ax.plot(v,i+off,marker=marker,color=color,linestyle='none',label=label if not i else None)
            ax.annotate(f'{v:.1f}',(v,i+off),xytext=(-5 if v>95 else 5,0),ha='right' if v>95 else 'left',va='center',textcoords='offset points',color=color,fontsize=9)
    ax.legend(loc='upper center',bbox_to_anchor=(.5,-.13),ncol=2,frameon=False)
    for ext in ('pdf','png'):fig.savefig(ROOT/('figure-5.'+ext),dpi=200)
if __name__=='__main__':main()
