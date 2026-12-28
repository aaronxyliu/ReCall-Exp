"""Pool end-to-end RQ4 single-group replay counts and cross-check prior runs."""
import sys,json,csv,zipfile
from pathlib import Path
from collections import Counter,defaultdict
D=Path(__file__).resolve().parent
t=Path(sys.argv[1])
datasets={'terser':'Terser','javascript-obfuscator':'javascript-obfuscator','js-confuser':'JS-Confuser'}
names={'full':'Full ReCall','pog':'POG only','sibling':'Source-order proximity','contains':'Lexical containment','call':'Call','other':'Other relations',
       'argument-reference':'Passes argument','callee-callback':'Receives argument','binding-reference':'Function reference'}
main=['sibling','contains','call','other']
def read(f):return json.loads(f.read_bytes())
def csvrows(f):
    with f.open() as stream:return list(csv.DictReader(stream))
def save(file,data):
    with (D/file).open('w',newline='') as f:
        w=csv.DictWriter(f,list(dict.fromkeys(k for r in data for k in r)),lineterminator='\n')
        w.writeheader()
        for r in data:w.writerow({k:round(v,6) if type(v)==float else v for k,v in r.items()})
def pct(a,b):return 100*a/b if b else None
def policies(a):return ['cache'] if a in ('full','pog') else ['cache','proxy']
static={(r['dataset'],r['subject'],r['arm']):r for r in csvrows(D.parent/'static-relations/by-repository.csv')}
base={(r['dataset'],r['subject']):r for r in csvrows(D.parent/'loo-replay/by-repository.csv') if r['arm']=='full'}
loo={(r['dataset'],r['arm'],r['policy']):r for r in csvrows(D.parent/'loo-replay/pooled.csv')}
jobs=read(t/'jobs.json')
assert len(jobs)==len(base)==105
rows=[];overlap=Counter();groups=defaultdict(list)
files=['jobs.json','audit.json','prep.log','index.log','combine.log','run.log']
for j in jobs:
    ds,s=j['dataset'],j['subject']
    path=t/ds/s
    runs=read(path/'scores.json')
    assert [(r['arm'],r['policy']) for r in runs]==[(a,p) for a in names for p in policies(a)]
    files.extend([str(Path(ds)/s/f) for f in ('scores.json','overlap.json')])
    for r in runs:
        a,p=r['arm'],r['policy']
        assert r['subject']==s and r['dataset']==ds and r['gt']==j['gt']
        assert r['correct']==r['pog']+r['ast']+r['model']<=r['assessed']<=r['predictions']
        assert r['pog']==runs[1]['correct'] and r['correct']<=r['gt']
        assert r['lost']-r['gained']==runs[0]['correct']-r['correct']
        assert len(r.pop('misses'))==r['uncached']
        if a=='full':
            ref=base[ds,s]
            for k in ('correct','assessed','predictions','pog','ast','model','rounds','prompts','rankings','gt'):
                assert r[k]==int(ref[k]),(ds,s,a,k,r[k],ref[k])
        ref=static[ds,s,{'full':'all','pog':'pog'}.get(a,'only-'+a)]
        for k in ('source_edges','bundle_edges','gt','pog'):
            assert r[k]==int(ref[k]),(ds,s,a,k,r[k],ref[k])
        if a=='pog':
            assert r['prompts']==r['rankings']==r['ast']==r['model']==0
            assert int(ref['assessed'])==r['assessed'] and int(ref['accepted'])==r['predictions']
        groups[ds,a,p].append(r)
        rows.append(r)
    masks=read(path/'overlap.json')
    for policy in ('cache','proxy'):
        hist={m['mask']:m['pairs'] for m in masks if m['policy']==policy}
        assert len(hist)==16 and sum(hist.values())==runs[0]['correct']-runs[1]['correct']
        for i,a in enumerate(main):
            r=next(r for r in runs if r['arm']==a and r['policy']==policy)
            assert sum(v for m,v in hist.items() if m & (1<<i))==r['correct']-r['gained']-r['pog']
        for m,v in hist.items():overlap[ds,policy,m]+=v
assert len(rows)==1680
pooled={};sides=[];masks=[];summary=[]
for ds in datasets:
    for a in names:
        for p in policies(a):
            sub=groups[ds,a,p]
            assert len(sub)==len(set(r['subject'] for r in sub))==35
            v={k:sum(r[k] for r in sub) for k in sub[0] if k not in ('dataset','subject','arm','policy')}
            v.update(recovery_pct=pct(v['correct'],v['gt']),precision_pct=pct(v['correct'],v['assessed']),
                additional_correct=v['correct']-v['pog'],gain_over_pog_pp=pct(v['correct']-v['pog'],v['gt']),
                miss_pct=pct(v['uncached'],v['prompts']),skipped_rankings_pct=pct(v['skipped_rankings'],v['rankings']),
                complete_repos=sum(not (r['uncached'] or r['skipped_rankings']) for r in sub),
                repos_gaining_over_pog=sum(r['correct']>r['pog'] for r in sub))
            pooled[ds,a,p]=dict(dataset=ds,arm=a,policy=p,**v)
            full=pooled[ds,'full','cache']
            v=pooled[ds,a,p]
            v['loss_pp']=pct(full['correct']-v['correct'],v['gt'])
            v['share_of_full_gain_pct']=pct(v['additional_correct']-v['gained'],full['additional_correct'])
            if a in main:
                prev=loo[ds,a,p]
                assert int(prev['gt'])==v['gt']
                sides.append(dict(dataset=ds,relation=names[a],policy=p,
                    without_R=prev['recovery_pct'],without_P=prev['precision_pct'],without_miss_pct=prev['miss_pct'],
                    only_R=v['recovery_pct'],only_P=v['precision_pct'],only_miss_pct=v['miss_pct'],
                    only_skipped_ranking_pct=v['skipped_rankings_pct'],only_gain_over_pog_pp=v['gain_over_pog_pp']))
        cached=pooled[ds,a,'cache'];proxy=pooled.get((ds,a,'proxy'),{})
        pair=dict(dataset=ds,kept=names[a])
        for p,record in [('cache',cached),('proxy',proxy)]:
            for k in ('recovery_pct','precision_pct','gain_over_pog_pp','correct','assessed','uncached','prompts','miss_pct','skipped_rankings_pct'):
                pair[p+'_'+k]=record.get(k)
        summary.append(pair)
    for p in ('cache','proxy'):
        for m in range(16):
            n=overlap[ds,p,m]
            masks.append(dict(dataset=ds,policy=p,mask=m,groups='+'.join(a for i,a in enumerate(main) if m&(1<<i)) or 'none',
                              count=n,pct_of_full_gain=pct(n,full['additional_correct'])))
save('by-repository.csv',rows)
save('pooled.csv',list(pooled.values()))
save('comparison.csv',summary)
save('without-vs-only.csv',sides)
save('overlap.csv',masks)
with zipfile.ZipFile(D/'counts.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
    for name in files:z.write(t/name,name)
print('Checked',len(rows),'runs,',len(pooled),'pooled rows,',len(sides),'paired comparisons')
def rates(row):
    return f"{row['recovery_pct']:.2f} / {row['precision_pct']:.2f}"
with (D/'results.md').open('w') as stream:
    def emit(s=''):print(s,file=stream)
    emit('# RQ4 单组关系消融（全流程离线回放）')
    emit()
    emit('每种变换覆盖相同的 35 个仓库。每次只保留指定关系组，保持初始 POG 锚点不变，重新迭代 AST 匹配、候选排序和语义验证，直到收敛。下表按仓库汇总计数后计算整体 Recovery 和 Precision。')
    emit()
    emit('Full ReCall 与归档运行逐对一致。POG only 为关闭全部边的对照。其他各行为离线估计。主回放在缺少 Qwen 判定时跳过对应候选；敏感性回放用按仓库交叉验证的逻辑回归估计缺失判定。多候选排序所需向量不完整时，两种方法都跳过本次排序。两者不构成上下界。')
    emit()
    emit('## 各条件的整体 Recovery / Precision（%）')
    emit()
    emit('|保留的关系|Terser|javascript-obfuscator|JS-Confuser|')
    emit('|---|---:|---:|---:|')
    for a in names:
        emit('|'+names[a]+'|'+'|'.join(rates(pooled[ds,a,'cache']) for ds in datasets)+'|')
    emit()
    emit('Other relations 包含 Passes argument、Receives argument 和 Function reference。表中最后三行将这三类关系各自单独保留。')
    for ds,title in datasets.items():
        full=pooled[ds,'full','cache']
        emit()
        emit(f"## {title}（{full['gt']:,} 对）")
        emit()
        emit('|仅保留|正确 / 可判定预测|比 POG 多恢复（对）|增幅（pp）|未缓存验证请求|跳过排序|敏感性回放 R / P（%）|')
        emit('|---|---:|---:|---:|---:|---:|---:|')
        for a in list(names)[2:]:
            r=pooled[ds,a,'cache']
            miss=f"{r['uncached']:,}/{r['prompts']:,} ({r['miss_pct']:.2f}%)"
            skip=f"{r['skipped_rankings']:,}/{r['rankings']:,} ({r['skipped_rankings_pct']:.2f}%)"
            emit(f"|{names[a]}|{r['correct']:,} / {r['assessed']:,}|{r['additional_correct']:,}|{r['gain_over_pog_pp']:.2f}|{miss}|{skip}|{rates(pooled[ds,a,'proxy'])}|")
        emit()
        emit('|关系|移除后 R / P（%）|仅保留 R / P（%）|')
        emit('|---|---:|---:|')
        for a in main:
            w=loo[ds,a,'cache']
            emit(f"|{names[a]}|{float(w['recovery_pct']):.2f} / {float(w['precision_pct']):.2f}|{rates(pooled[ds,a,'cache'])}|")
        emit()
        for p,label in [('cache','主回放'),('proxy','敏感性回放')]:
            n=overlap[ds,p,0]
            emit(f"{label}中，Full ReCall 在 POG 之后新增的 {full['additional_correct']:,} 个正确匹配中，有 {n:,} 个（{pct(n,full['additional_correct']):.2f}%）未被四种单组配置中的任何一种恢复。")
    emit()
    emit('验证请求按每个仓库和配置内的不同提示词计数。排序按访问次数计数。缓存缺口可能改变后续锚点和候选集合，因而不能把以上差异全部归因于关系本身。')
