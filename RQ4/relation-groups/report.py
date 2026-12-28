"""Score the two relation families under both cache policies. No inference."""
import csv,json,sys,statistics,zipfile
from pathlib import Path
from collections import Counter,defaultdict
D=Path(__file__).resolve().parent
T=Path(sys.argv[1])
ds={'qualified':'Original','terser':'Terser','javascript-obfuscator':'javascript-obfuscator','js-confuser':'JS-Confuser'}
arms=['full','pog','semantic','structural']
policies=['cache','proxy']
def read(f):return json.loads(f.read_bytes())
def csvrows(f):
    with f.open() as h:return list(csv.DictReader(h))
def save(name,rows):
    with (D/name).open('w',newline='') as h:
        w=csv.DictWriter(h,list(rows[0]),lineterminator='\n')
        w.writeheader()
        for r in rows:w.writerow({k:round(v,6) if type(v)==float else v for k,v in r.items()})
def pct(x,y):return 100*x/y if y else None
def rates(r):
    return {**r,'recovery':pct(r['correct'],r['gt']),'precision':pct(r['correct'],r['assessed']),
        'missing_pct':pct(r['uncached'],r['prompts']),'skipped_pct':pct(r['skipped_rankings'],r['rankings'])}
static={(r['dataset'],r['subject'],r['arm']):r for r in csvrows(D.parent/'static-relations/by-repository.csv')}
ref={(r['dataset'],r['subject']):r for r in csvrows(D.parent/'only-replay/by-repository.csv') if r['arm']=='full'}
orig={r['subject']:r for r in csvrows(D.parents[1]/'RQ3/relations/offline-subjects.csv') if r['arm']=='full'}
rows=[];masks=[];files=[];groups=defaultdict(dict)
for root in [T/'orig',T]:
    files.extend(root/f for f in ('jobs.json','audit.json','prep.log','index.log','combine.log','run.log'))
    for j in read(root/'jobs.json'):
        d,s=j['dataset'],j['subject']
        path=root/d/s
        files.extend(path/f for f in ('scores.json','overlap.json'))
        runs=read(path/'scores.json')
        assert [(r['arm'],r['policy']) for r in runs]==[(a,p) for a in arms for p in (['cache'] if a in arms[:2] else policies)]
        for r in runs:
            a,p=r['arm'],r['policy']
            assert d==r['dataset'] and s==r['subject'] and r['gt']==j['gt']
            assert r['correct']==r['pog']+r['ast']+r['model']<=r['assessed']<=r['predictions']
            assert r['pog']==runs[1]['correct'] and r['correct']<=r['gt']
            assert r['lost']-r['gained']==runs[0]['correct']-r['correct']
            assert len(r.pop('misses'))==r['uncached']
            old=static[d,s,'all' if a=='full' else a]
            for k in ['gt','pog','source_edges','bundle_edges']:assert r[k]==int(old[k]),(d,s,a,k)
            if a=='full':
                b=orig[s] if d=='qualified' else ref[d,s]
                for k in ['correct','assessed','predictions','prompts']:
                    assert r[k]==int(b['union_labeled' if k=='assessed' and d=='qualified' else k]),(d,s,k)
            if a=='pog':
                assert not r['rankings']+r['prompts'] and r['assessed']==int(old['assessed'])
            assert s not in groups[d,a,p]
            groups[d,a,p][s]=r
            rows.append(rates(r))
        for k in ['source_edges','bundle_edges']:assert runs[2][k]+runs[4][k]==runs[0][k]
        hist=read(path/'overlap.json')
        for p in policies:
            n={r['mask']:r['pairs'] for r in hist if r['policy']==p}
            assert len(n)==4 and sum(n.values())==runs[0]['correct']-runs[1]['correct']
            for i,a in enumerate(arms[2:],1):
                r=groups[d,a,p][s]
                assert n[i]+n[3]==r['correct']-r['gained']-r['pog']
            masks.append(dict(dataset=d,subject=s,policy=p,neither=n[0],semantic_exclusive=n[1],structural_exclusive=n[2],both=n[3]))
assert len(rows)==840 and len(masks)==280
assert all(set(g)==set(orig) for g in groups.values()) and len(orig)==35
pooled={}
for (d,a,p),g in groups.items():
    v={k:sum(r[k] for r in g.values()) for k in next(iter(g.values())) if k not in ('dataset','subject','arm','policy')}
    pooled[d,a,p]=rates(dict(dataset=d,arm=a,policy=p,**v))
out=[]
for d in ds:
    f=pooled[d,'full','cache']
    for p in policies:
        a,b=[pooled[d,k,p] for k in arms[2:]]
        ag,bg=[groups[d,k,p] for k in arms[2:]]
        delta=a['correct']-b['correct']
        diffs=[(ag[s]['correct']-bg[s]['correct'],ag[s]['gt']) for s in orig]
        loo=[pct(delta-x,f['gt']-g) for x,g in diffs]
        n={k:sum(m[k] for m in masks if m['dataset']==d and m['policy']==p) for k in list(masks[0])[3:]}
        total=f['correct']-f['pog']
        assert sum(n.values())==total
        out.append(dict(dataset=d,policy=p,semantic_minus_structural_pp=pct(delta,f['gt']),
            adding_semantic_pp=f['recovery']-b['recovery'],adding_structural_pp=f['recovery']-a['recovery'],
            macro_gap_pp=statistics.mean(pct(x,g) for x,g in diffs),semantic_wins=sum(x>0 for x,g in diffs),
            structural_wins=sum(x<0 for x,g in diffs),ties=sum(x==0 for x,g in diffs),
            omit_one_repo_min_pp=min(loo),omit_one_repo_max_pp=max(loo),
            full_non_pog=total,**n,**{k+'_pct':pct(v,total) for k,v in n.items()}))
save('by-repository.csv',rows)
save('overlap.csv',masks)
save('pooled.csv',list(pooled.values()))
save('effects.csv',out)
with zipfile.ZipFile(D/'counts.zip','w',zipfile.ZIP_DEFLATED) as z:
    for f in files:z.write(f,f.relative_to(T))
with zipfile.ZipFile(D/'counts.zip') as z:assert z.testzip() is None and len(z.namelist())==292
print('Verified',len(rows),'replays and',len(masks),'overlaps')
def pair(r):return f"{r['recovery']:.2f} / {r['precision']:.2f}"
with (D/'results.md').open('w') as h:
    def line(s=''):print(s,file=h)
    line('# FRG 关系分组消融')
    line()
    line('Semantic 组包括 Call、Passes argument、Receives argument、Function reference。Structural 组包括 Lexical containment 和 Source-order proximity。移除一组等价于仅保留另一组。')
    line()
    line('同一批 35 个仓库，四种输入分别使用各自的标注和 POG 锚点。每次同时过滤两侧 FRG，重新迭代至收敛。按所有仓库汇总，Recovery 为正确匹配数除以标注对数，Precision 为正确匹配数除以至少一端有标注的预测数。原始输入与三种变换分别使用 16K 和 32K 的历史模型配置，缓存分开。')
    for p in policies:
        line()
        line('## '+('主回放，缺少验证判定时跳过候选' if p=='cache' else '敏感性回放，按仓库五折交叉拟合逻辑回归补估缺失判定'))
        line()
        line('表内为 Recovery / Precision（%）。后两列为 Full 与仅保留另一组相比的 Recovery 净增量（百分点）。')
        line()
        line('|输入|标注对|POG only|Semantic only|Structural only|Full|加入 Semantic|加入 Structural|')
        line('|---|---:|---:|---:|---:|---:|---:|---:|')
        for r in out:
            if r['policy']!=p:continue
            d=r['dataset']
            f=pooled[d,'full','cache']
            a,b=[pooled[d,k,p] for k in arms[2:]]
            line(f"|{ds[d]}|{f['gt']:,}|{pair(pooled[d,'pog','cache'])}|{pair(a)}|{pair(b)}|{pair(f)}|{r['adding_semantic_pp']:.2f}|{r['adding_structural_pp']:.2f}|")
        line()
        line('下表仅统计 Full 在 POG 之后新增的正确匹配，分母为第二列。各列表示相同匹配在两次单组回放中的出现情况。')
        line()
        line('|输入|新增正确匹配|两组各自都能找回|仅 Semantic 找回|仅 Structural 找回|两组分别跑均未找回|')
        line('|---|---:|---:|---:|---:|---:|')
        for r in out:
            if r['policy']!=p:continue
            line(f"|{ds[r['dataset']]}|{r['full_non_pog']:,}|"+'|'.join(f"{r[k]:,} ({r[k+'_pct']:.2f}%)" for k in ['both','semantic_exclusive','structural_exclusive','neither'])+'|')
        line()
        line('按仓库对比 Recovery。差值为 Semantic 减 Structural，单位为百分点。最后两列分别报告两种单组运行中缺失的验证判定占比和跳过排序的比例，均按 Semantic / Structural 排列。')
        line()
        line('|输入|Semantic 胜 / Structural 胜 / 平|汇总差值|仓库平均差值|逐个剔除仓库的汇总差值范围|缺判定（%）|跳过排序（%）|')
        line('|---|---:|---:|---:|---:|---:|---:|')
        for r in out:
            if r['policy']!=p:continue
            d=r['dataset']
            a,b=[pooled[d,k,p] for k in arms[2:]]
            line(f"|{ds[d]}|{r['semantic_wins']} / {r['structural_wins']} / {r['ties']}|{r['semantic_minus_structural_pp']:+.2f}|{r['macro_gap_pp']:+.2f}|{r['omit_one_repo_min_pp']:+.2f} 至 {r['omit_one_repo_max_pp']:+.2f}|{a['missing_pct']:.2f} / {b['missing_pct']:.2f}|{a['skipped_pct']:.2f} / {b['skipped_pct']:.2f}|")
    line()
    line('Full 的匹配顺序、阶段和轮次均已与原归档核对。每个仓库和配置内按不同提示词统计验证请求。候选多于一个且向量不足时，两种回放都跳过该次排序。缺失判定、排序变化和一对一冲突均可能改变后续扩展路径。仅在 Full 中找回的匹配不能直接等同于必须经过混合边路径的匹配。两种策略均为离线估计，未新增 LLM 或 embedding 调用。')
header='dataset subject shared_functions semantic_edges semantic_preserved structural_edges structural_preserved'.split()
with (T/'diagnostic.csv').open() as f:
    diag=[{k:(v if k in header[:2] else int(v)) for k,v in r.items()} for r in csv.DictReader(f,fieldnames=header)]
assert len(diag)==140
save('shared-edges.csv',diag)
with (D/'results.md').open('a') as h:
    line()
    line('## 共同标注函数上的边保留率')
    line()
    line('仅用于事后解释。对每个仓库取四种输入均有标注的同一批源码函数，只统计两端都在该集合内的源码边。检查 bundle 侧是否可以找到同类型、同方向的对应边。此比例不涉及候选排名和模型验证，不能代替端到端 Recovery。')
    line()
    line('|输入|共同标注函数|Semantic 保留数 / 总数|Structural 保留数 / 总数|')
    line('|---|---:|---:|---:|')
    for d in ds:
        records=[r for r in diag if r['dataset']==d]
        assert {r['subject'] for r in records}==set(orig)
        n={k:sum(r[k] for r in records) for k in header[2:]}
        def ratio(k):
            c,e=n[k+'_preserved'],n[k+'_edges']
            return f'{c:,} / {e:,} ({pct(c,e):.2f}%)'
        line(f"|{ds[d]}|{n['shared_functions']:,}|{ratio('semantic')}|{ratio('structural')}|")
with zipfile.ZipFile(D/'counts.zip','a',zipfile.ZIP_DEFLATED) as z:z.write(T/'diagnostic.csv','diagnostic.csv')
