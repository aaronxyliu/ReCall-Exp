"""Re-score FRG expansions from frozen replay counts. Run with python3 post-pog.py."""
import csv
from collections import defaultdict
from pathlib import Path
D=Path(__file__).resolve().parent
def read(f):
    with f.open() as stream:return list(csv.DictReader(stream))
def save(name,rows):
    with (D/name).open('w',newline='') as stream:
        w=csv.DictWriter(stream,list(rows[0]),lineterminator='\n')
        w.writeheader()
        for r in rows:w.writerow({k:round(v,6) if isinstance(v,float) else v for k,v in r.items()})
def pct(x,y):return 100*x/y if y else None
names={'qualified':'Original','terser':'Terser','javascript-obfuscator':'javascript-obfuscator','js-confuser':'JS-Confuser'}
group=read(D/'by-repository.csv')
anchors={(r['dataset'],r['subject']):r for r in group if r['arm']=='pog'}
assert len(anchors)==140
def counts(r,a):
    assert r['gt']==a['gt'] and r['pog']==a['correct']==a['pog']
    c=int(r['correct'])-int(a['correct'])
    n=int(r['gt'])-int(a['correct'])
    p=int(r['assessed'])-int(a['assessed'])
    assert c==int(r['ast'])+int(r['model']) and 0<=c<=min(n,p)
    assert p<=int(r['predictions'])-int(a['predictions'])
    return dict(gt=int(r['gt']),pog_correct=int(a['correct']),pog_assessed=int(a['assessed']),
                remaining_gt=n,frg_correct=c,frg_assessed=p,frg_errors=p-c,ast_correct=int(r['ast']),model_correct=int(r['model']))
def score(v):
    return dict(**v,recovery_pct=pct(v['frg_correct'],v['remaining_gt']),precision_pct=pct(v['frg_correct'],v['frg_assessed']),
                contribution_to_overall_pp=pct(v['frg_correct'],v['gt']))
raw=[];groups=defaultdict(dict)
for src,records in [('groups',group),('only',read(D.parent/'only-replay/by-repository.csv')),('without',read(D.parent/'loo-replay/by-repository.csv'))]:
    for r in records:
        d,s,a,p=(r[k] for k in ['dataset','subject','arm','policy'])
        v=counts(r,anchors[d,s])
        if a=='pog':
            assert v['frg_correct']==v['frg_assessed']==0
            continue
        if src!='groups' and a=='full':
            assert groups[d,'full',p][s]==v
            continue
        if src!='groups' and a=='semantic':
            assert groups[d,'structural',p][s]==v
            continue
        variant=a if src=='groups' else src+'-'+a
        assert s not in groups[d,variant,p]
        groups[d,variant,p][s]=v
        if src=='groups':raw.append(dict(dataset=d,subject=s,variant=variant,policy=p,**score(v)))
pool={}
for key,g in groups.items():
    d,a,p=key
    assert len(g)==35 and set(g)==set(groups[d,'full','cache'])
    v=score({k:sum(x[k] for x in g.values()) for k in next(iter(g.values()))})
    pool[key]=dict(dataset=d,variant=a,policy=p,**v)
for r in read(D/'pooled.csv'):
    if r['arm']=='pog':continue
    v=pool[r['dataset'],r['arm'],r['policy']]
    assert v['frg_correct']==int(r['correct'])-int(r['pog'])
    assert v['frg_assessed']==int(r['assessed'])-v['pog_assessed']
    assert v['remaining_gt']==int(r['gt'])-int(r['pog'])
assert len(raw)==700
def compare(v,full):
    assert v['remaining_gt']==full['remaining_gt']
    n=full['frg_correct']
    delta=v['frg_correct']-n
    v.update(full_frg_correct=n,net_pair_change=delta,recovery_change_pct=pct(delta,n))
for (d,a,p),v in pool.items():
    compare(v,pool[d,'full','cache'])
for v in raw:
    compare(v,groups[v['dataset'],'full','cache'][v['subject']])
for (d,a,p),v in pool.items():
    assert v['net_pair_change']==sum(x['frg_correct']-groups[d,'full','cache'][s]['frg_correct']
                                    for s,x in groups[d,a,p].items())
save('post-pog-repositories.csv',raw)
save('post-pog.csv',[v for (d,a,p),v in pool.items() if a in ('full','structural','semantic')])
save('post-pog-relations.csv',[v for (d,a,p),v in pool.items() if a.startswith(('only-','without-'))])
def rp(v):return f"{v['recovery_pct']:.2f} / {v['precision_pct']:.2f}"
with (D/'post-pog.md').open('w') as stream:
    def line(s=''):print(s,file=stream)
    line('# FRG 扩展阶段的恢复率与精度')
    line()
    line('固定 POG 初始锚点，仅评价其后通过 AST 匹配和模型验证新增的预测。Semantic 包括调用、传参、接收参数及函数引用，Structural 包括词法包含与源码顺序邻近。每种输入合并 35 个仓库的原始计数后再计算百分比。')
    line()
    line('- Recovery = FRG 新增正确匹配数 /（全部标注对数 − POG 正确匹配数）。POG 错配涉及的未恢复真值仍留在分母内。')
    line('- Precision = FRG 新增正确匹配数 / FRG 新增可评估预测数。可评估表示至少一端有标注，分母排除 POG 的正确和错误预测。')
    line('- Recovery 相对变化 =（消融后 FRG 正确恢复对数 − 完整 FRG 正确恢复对数）/ 完整 FRG 正确恢复对数 × 100%。按净数量计算，消融后新找回的正确匹配会抵消一部分损失。逐仓库 CSV 中完整 FRG 恢复数为零时，相对变化留空。')
    for p,label in [('cache','主回放，跳过缺失的验证判定'),('proxy','敏感性回放，用按仓库交叉拟合的逻辑回归补估缺失判定')]:
        line()
        line('## '+label)
        line()
        line('移除 Semantic 即仅保留 Structural，移除 Structural 即仅保留 Semantic。括号内为相对完整 FRG 的变化。')
        line()
        line('|输入|完整 FRG 正确恢复对数|移除 Semantic 后|移除 Structural 后|')
        line('|---|---:|---:|---:|')
        for d,title in names.items():
            def after(a):
                v=pool[d,a,p]
                return f"{v['frg_correct']:,} ({v['recovery_change_pct']:+.2f}%)"
            line(f"|{title}|{pool[d,'full','cache']['frg_correct']:,}|{after('structural')}|{after('semantic')}|")
        line()
        line('各组的绝对指标为 Recovery / Precision（%）。')
        line()
        line('|输入|剩余标注对|Semantic only|Structural only|两组合用|')
        line('|---|---:|---:|---:|---:|')
        for d,title in names.items():
            f=pool[d,'full','cache']
            a,b=[pool[d,k,p] for k in ('semantic','structural')]
            assert f['remaining_gt']==a['remaining_gt']==b['remaining_gt']
            line(f"|{title}|{f['remaining_gt']:,}|{rp(a)}|{rp(b)}|{rp(f)}|")
    line()
    line('两组合用的匹配与归档逐对一致。单组数据是离线估计。两种策略都在多候选排序缺少向量时跳过该次排序。')
