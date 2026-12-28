"""Table 7 cross-module ablation. Aggregate only accepted correct matches after POG."""
import sys,csv,json,zipfile
from pathlib import Path
from collections import defaultdict
t=Path(sys.argv[1])
D=Path(__file__).resolve().parent
fixtures=D.parent/'relation-groups'
old=D.parents[1]/'RQ3/sim-ablation/cross-module'
names={'qualified':'Original','terser':'Terser','javascript-obfuscator':'JS-Obf.','js-confuser':'JS-Confuser'}
policies=['cache','proxy']
def rows(file):
    with file.open() as stream:return list(csv.DictReader(stream))
def write(name,items):
    with (D/name).open('w') as stream:
        w=csv.DictWriter(stream,list(items[0]),lineterminator='\n')
        w.writeheader()
        for r in items:w.writerow({k:round(v,6) if isinstance(v,float) else v for k,v in r.items()})
def pct(a,b):return 100*a/b if b else None
def read(f):return json.loads(f.read_bytes())
controls={(r['dataset'],r['subject']):r for r in rows(fixtures/'by-repository.csv') if r['arm']=='full'}
prior={r['subject']:r for r in rows(old/'cross-module-by-repository.csv') if r['variant']=='no-cross-module'}
origreach={r['subject']:r for r in rows(old/'thresholds/reachability.csv') if r['tau']=='1'}
assert len(controls)==140 and len(prior)==len(origreach)==35
files=[];jobs={};observed=defaultdict(dict);audits=[]
def measures(v):
    return dict(anchor_pct=pct(v['pog_tp'],v['gt']),relative_change_pct=pct(-v['net_loss'],v['full_tp']),
                disconnected_pct=pct(v['disconnected'],v['full_tp']),miss_pct=pct(v['uncached'],v['prompts']),
                skipped_pct=pct(v['skipped_rankings'],v['rankings']))
for root in (t/'orig',t):
    files.extend(root/name for name in ('jobs.json','audit.json','prep.log','index.log','combine.log','run.log'))
    for j in read(root/'jobs.json'):
        ds,s=j['dataset'],j['subject']
        path=root/ds/s
        jobs[ds,s]=path
        if not (path/'hits.json').exists() and '--partial' in sys.argv:continue
        files.extend(path/name for name in ('hits.json','scores.json'))
        info=read(path/'scores.json')
        f,c,q=info['rows']
        assert [r['arm'] for r in (f,c,q)]==['full','cut','cut'] and c['policy']=='cache' and q['policy']=='proxy'
        for k in ('gt','correct','pog','ast','model','assessed','prompts','rounds','predictions','source_edges','bundle_edges'):
            assert f[k]==int(controls[ds,s][k]),(ds,s,k)
        for r in (f,c,q):
            assert r['subject']==s and r['dataset']==ds and r['gt']==j['gt'] and r['pog']==f['pog']
            assert r['correct']==r['pog']+r['ast']+r['model']<=r['assessed']
            assert r['lost']-r['gained']==f['correct']-r['correct']
            assert r['skipped_rankings']<=r['rankings'] and r['uncached']<=r['prompts']
        for side in ['source','bundle']:
            edges=info[side]['counts']
            removed=sum(r['cross_file']+r['within_file_cross_module'] for r in edges.values())
            k=side+'_edges'
            assert removed==f[k]-c[k] and c[k]==q[k]
            if ds=='qualified':assert removed==int(prior[s]['removed_'+side])
            for kind,v in edges.items():audits.append(dict(dataset=ds,subject=s,side=side,kind=kind,**v))
        if ds=='qualified':assert info['disconnected']==int(origreach[s]['frg_disconnected'])
        hits={k:set(v) for k,v in read(path/'hits.json').items()}
        assert len(hits['all'])==j['gt'] and len(hits['pog'])==f['pog'] and len(hits['disconnected'])==info['disconnected']
        assert hits['disconnected']<=hits['cache/full']
        for r in (f,c,q):
            v=hits[r['policy']+'/'+r['arm']]
            assert len(v)==r['correct']-r['pog'] and v<=hits['all'] and v.isdisjoint(hits['pog'])
            if r!=f:
                assert v.isdisjoint(hits['disconnected'])
                assert r['lost']==len(hits['cache/full']-v) and r['gained']==len(v-hits['cache/full'])
        observed[s][ds]=(hits,info['rows'])
print('Checked',sum(map(len,observed.values())),'input sets')
if '--partial' in sys.argv:sys.exit()
assert len(jobs)==140 and set(prior)==set(observed)
raw=[];common=[];diagnostics=[]
for s,results in observed.items():
    assert set(results)==set(names)
    subset=set.intersection(*(x['all'] for x,_ in results.values()))
    assert all(x['all']<=results['qualified'][0]['all'] for x,_ in results.values())
    for ds,(h,(f,c,q)) in results.items():
        for v in (c,q):
            cut=h[v['policy']+'/cut']
            full=h['cache/full']
            r=dict(gt=f['gt'],pog_tp=f['pog'],full_tp=len(full),cut_tp=len(cut),net_loss=len(full)-len(cut),
                   lost=v['lost'],gained=v['gained'],disconnected=len(h['disconnected']),prompts=v['prompts'],uncached=v['uncached'],
                   rankings=v['rankings'],skipped_rankings=v['skipped_rankings'],source_removed=f['source_edges']-v['source_edges'],
                   bundle_removed=f['bundle_edges']-v['bundle_edges'])
            raw.append(dict(dataset=ds,subject=s,policy=v['policy'],**r,**measures(r)))
            common.append(dict(dataset=ds,subject=s,policy=v['policy'],gt=len(subset),pog_tp=len(h['pog']&subset),
                               full_tp=len(full&subset),cut_tp=len(cut&subset),disconnected=len(h['disconnected']&subset)))
def total(items,cols):return {k:sum(r[k] for r in items) for k in cols}
summary=[];comp=[];omit=[]
for p in policies:
    for ds in names:
        items=[r for r in raw if r['dataset']==ds and r['policy']==p]
        assert len(items)==35
        v=total(items,[k for k in items[0] if k not in {'dataset','subject','policy'} and not k.endswith('_pct')])
        assert v['net_loss']==v['lost']-v['gained']==v['full_tp']-v['cut_tp']
        for r in items:
            omit.append(dict(policy=p,dataset=ds,omitted=r['subject'],delta_pct=pct(r['net_loss']-v['net_loss'],v['full_tp']-r['full_tp'])))
        summary.append(dict(dataset=ds,policy=p,**v,**measures(v)))
        common_rows=[r for r in common if r['dataset']==ds and r['policy']==p]
        u=total(common_rows,['gt','pog_tp','full_tp','cut_tp','disconnected'])
        assert u['gt']==50978
        comp.append(dict(dataset=ds,policy=p,**u,relative_change_pct=pct(u['cut_tp']-u['full_tp'],u['full_tp'])))
assert [r['full_tp'] for r in summary[:4]]==[23998,37159,34117,26476]
write('summary.csv',summary);write('by-repository.csv',raw);write('common.csv',comp);write('common-by-repository.csv',common)
write('omit-one.csv',omit);write('edge-audit.csv',audits)
for r in summary:print(r)
def sel(items,d,p='cache'):
    return next(r for r in items if r['dataset']==d and r['policy']==p)
def make_row(label,cells):return '| '+label+' | '+' | '.join(cells)+' |'
def cell(v):return f"{v['cut_tp']:,} ({v['relative_change_pct']:+.2f}%)"
def table(items):
    return [make_row('FRG Configuration',names.values()),'|---|---:|---:|---:|---:|',
            make_row('Full FRG (non-POG TP)',[f"{sel(items,ds)['full_tp']:,}" for ds in names]),
            make_row('w/o Cross-module edges',[cell(sel(items,ds)) for ds in names]),
            make_row('w/o Cross-module edges（代理补估）',[cell(sel(items,ds,'proxy')) for ds in names])]
lines=['# 跨模块边对 FRG 恢复的影响','',
'同一批 35 个仓库，POG 阈值为 1。所有表格均排除 POG 直接恢复的匹配。按仓库汇总正确匹配数，括号内为（删边后 TP − 完整 FRG TP）/ 完整 FRG TP。','',
*table(summary),'','## 主回放检查','',
'|输入|标注对|初始锚点覆盖率|净减少|删边后失去锚点路径的完整图 TP|缺失验证判定|跳过排序|','|---|---:|---:|---:|---:|---:|---:|']
for ds,title in names.items():
    r=sel(summary,ds)
    lines.append(f"|{title}|{r['gt']:,}|{r['anchor_pct']:.2f}%|{r['net_loss']:,}|{r['disconnected']:,} ({r['disconnected_pct']:.2f}%)|{r['miss_pct']:.2f}%|{r['skipped_pct']:.2f}%|")
lines+=['','完整图 TP 中，删边后在源码侧或 bundle 侧无法从任何已接受 POG 锚点沿无向边到达的匹配，记为失去锚点路径。其分母为完整图的非 POG 正确匹配。可达并不保证通过排名和验证。净减少还计入删边后新增的其他正确匹配。','',
'## 相同标注子集','',
'在每个仓库按库、源码函数和原始 bundle 中的函数标识求交集，共 50,978 对。匹配过程不变，完成后才限制计分范围，各列仍分别排除自己的 POG 匹配。','',
*table(comp),'','## 仓库影响','',
'每次从四列同时去掉一个仓库，重新汇总其余 34 个仓库的损失。正差值表示删边损失比 Original 大。区间只反映单个仓库的影响。','',
'|输入|相对变化范围|比 Original 多损失的百分点范围|损失更大的次数|','|---|---:|---:|---:|']
for ds,title in names.items():
    def deltas(d):
        return {r['omitted']:r['delta_pct'] for r in omit if r['dataset']==d and r['policy']=='cache'}
    x,y=deltas('qualified'),deltas(ds)
    diff=[x[k]-y[k] for k in x]
    lines.append(f"|{title}|{min(y.values()):.2f}% 至 {max(y.values()):.2f}%|{min(diff):+.2f} 至 {max(diff):+.2f}|{sum(v>0 for v in diff)}/35|" if ds!='qualified' else f"|Original|{min(x.values()):.2f}% 至 {max(x.values()):.2f}%|—|—|")
lines+=['','## 回放口径','',
'在源码和 bundle 两侧的已建图上，移除跨文件边，以及同一文件内两个端点的已知模块集合互不相交的边。保留同文件内无法确定边界的关系。该实验测量可识别跨模块边的作用，模块解析器仍启用。','',
'各组保持 POG 锚点、AST 快速匹配、top-3 排序和一对一分配规则不变，重新迭代至收敛。完整图逐对、逐轮复现原归档。主回放遵循 Table 7 的精确缓存策略，缺失验证判定时跳过该候选。敏感性回放按仓库五折交叉拟合逻辑回归补估缺失的验证判定。两者都跳过向量不完整的多候选排序，均为离线估计。未发起新模型请求。','',
'前一轮阈值实验在原始数据上使用额外验证缓存、补充排序向量与另一套代理模型，得到 21,668 对。此处复用 Table 7 的回放设置，四种输入均按同一缺失处理规则比较。原始和变换后的归档模型上下文窗口分别为 16K 和 32K，分池使用。']
(D/'results.md').write_text('\n'.join(lines)+'\n')
with zipfile.ZipFile(D/'records.zip','w',zipfile.ZIP_DEFLATED) as z:
    for f in files:z.write(f,f.relative_to(t))
with zipfile.ZipFile(D/'records.zip') as z:
    assert z.testzip() is None and len(z.namelist())==292
    for f in files:assert z.read(str(f.relative_to(t)))==f.read_bytes()
