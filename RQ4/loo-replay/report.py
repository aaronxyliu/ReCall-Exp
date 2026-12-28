from pathlib import Path
from collections import defaultdict
import csv,json,sys,zipfile
t=Path(sys.argv[1])
out=Path(__file__).parent
read=lambda p:json.loads(p.read_bytes())
def save(f,rows):
    with (out/f).open('w',newline='') as s:
        w=csv.DictWriter(s,list(dict.fromkeys(k for row in rows for k in row)),lineterminator='\n')
        w.writeheader()
        for row in rows:
            w.writerow({k:round(v,6) if type(v)==float else v for k,v in row.items()})
def pct(x,y):return 100*x/y if y else None
controls={'terser':(56333,46630,50844),'javascript-obfuscator':(51609,37384,41473),'js-confuser':(54233,27191,30519)}
totals=defaultdict(list)
all_rows=[]
misses=defaultdict(set)
jobs=read(t/'jobs.json')
files=['jobs.json','audit.json','run.log','prep.log','index.log','combine.log']
for job in jobs:
    ds,subject=job['dataset'],job['subject']
    path=t/ds/subject/'scores.json'
    vals=read(path)
    assert len(vals)==11
    files.append(str(path.relative_to(t)))
    for row in vals:
        arm=row['arm'];policy=row['policy']
        assert row['dataset']==ds and row['subject']==subject
        assert row['correct']==row['pog']+row['ast']+row['model']<=row['assessed']<=row['predictions']
        assert row['gt']==job['gt'] and row['correct']<=row['gt']
        assert row['pog']==vals[0]['pog']
        assert row['lost']-row['gained']==vals[0]['correct']-row['correct']
        if arm=='full':
            count=read(Path(job['archive']).parent/'table-counts.json')
            assert row['correct']==count.get('overall_correct',0)
            for k,col in [('pog','pog_correct'),('ast','ast_correct'),('model','validation_correct')]:
                assert row[k]==count.get(col,0)
            assert row['uncached']==row['skipped_rankings']==row['other_cache']==0
        hashes=row.pop('misses')
        assert len(hashes)==row['uncached']
        misses[ds,policy].update(hashes)
        totals[ds,arm,policy].append(row)
        all_rows.append(row)
assert len(all_rows)==1155
pooled=[];paired=[]
for ds,baseline in controls.items():
    for arm in ('full','sibling','contains','call','other','semantic'):
        pair=dict(dataset=ds,removed=arm if arm!='full' else 'none')
        for policy in (['cache'] if arm=='full' else ['cache','proxy']):
            rows=totals[ds,arm,policy]
            assert len(rows)==len({r['subject'] for r in rows})==35
            c={k:sum(r[k] for r in rows) for k in rows[0] if k not in ('dataset','arm','policy','subject')}
            gt,correct,assessed=c['gt'],c['correct'],c['assessed']
            if arm=='full':assert (gt,correct,assessed)==baseline
            c.update(recovery_pct=pct(correct,gt),precision_pct=pct(correct,assessed),
              loss_pp=pct(baseline[1]-correct,gt),precision_change_pp=pct(correct,assessed)-pct(baseline[1],baseline[2]),
              miss_pct=pct(c['uncached'],c['prompts']),skipped_rankings_pct=pct(c['skipped_rankings'],c['rankings']),
              complete_repos=sum(not (r['uncached'] or r['skipped_rankings']) for r in rows),
              fewer_correct=sum(r['lost']>r['gained'] for r in rows),
              more_correct=sum(r['lost']<r['gained'] for r in rows))
            pooled.append(dict(dataset=ds,arm=arm,policy=policy,**c))
            for k in ['recovery_pct','precision_pct','loss_pp','miss_pct','uncached','skipped_rankings_pct','skipped_rankings']:
                pair[policy+'_'+k]=c[k]
            print(ds,arm,policy,*[round(c[k],3) for k in ('recovery_pct','precision_pct','loss_pp','miss_pct','skipped_rankings_pct','uncached','skipped_rankings','complete_repos','fewer_correct')])
        paired.append(pair)
    for policy in ('cache','proxy'):print(ds,policy,len(misses[ds,policy]),'distinct uncached prompts across all five cuts')
save('by-repository.csv',all_rows)
save('pooled.csv',pooled)
save('comparison.csv',paired)
save('proxy-check.csv',[dict(dataset=ds,**v) for ds,v in read(t/'audit.json').items()])
with zipfile.ZipFile(out/'counts.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
    for name in files:z.write(t/name,name)
labels={'terser':'Terser','javascript-obfuscator':'javascript-obfuscator','js-confuser':'JS-Confuser'}
edges={'full':'Full ReCall','sibling':'w/o Source-order proximity','contains':'w/o Lexical containment','call':'w/o Call','other':'w/o Other relations','semantic':'w/o Call + Other relations'}
with (out/'results.md').open('w') as file:
    def say(s=''):print(s,file=file)
    say('# RQ4 全流程 Leave-One-Out 离线回放')
    say()
    say('每个条件均覆盖 35 个仓库。Full ReCall 行与原始运行的匹配顺序、轮次、三阶段正确数和汇总精度分母一致。消融行是带缓存缺口的回放值，不能作为重新运行 Qwen 的实测结果。')
    say()
    say('Recovery 和 Precision 均包含 POG、AST、语义验证三个阶段的最终结果。Recovery 分母为全部可评估的真值对，Precision 分母为至少一端有标签的预测。下降 pp 相对于同一数据集的 Full ReCall。')
    say()
    say('主回放只允许原始 Qwen 判定通过的语义匹配。遇到未见的验证请求时跳过该候选，继续尝试其余 Top-3。敏感性回放用按仓库交叉验证的逻辑回归补判缺失请求。两种回放遇到缺向量且有多个候选时都跳过该次排序。两者均不是上下界。')
    say()
    for ds,title in labels.items():
        say('## '+title+'（'+format(controls[ds][0],',')+' 对）')
        say()
        say('|配置|Recovery %|Precision %|下降 pp|正确 / 可判定预测|验证缺口|跳过排序|敏感性回放 R / P (%)|')
        say('|---|---:|---:|---:|---:|---:|---:|---:|')
        for r in pooled:
            if r['dataset']!=ds or r['policy']!='cache':continue
            arm=r['arm']
            extra=next((f"{a['recovery_pct']:.2f} / {a['precision_pct']:.2f}" for a in pooled if a['dataset']==ds and a['arm']==arm and a['policy']=='proxy'),'—')
            say(f"|{edges[arm]}|{r['recovery_pct']:.2f}|{r['precision_pct']:.2f}|{r['loss_pp']:.2f}|{r['correct']:,} / {r['assessed']:,}|{r['uncached']:,} / {r['prompts']:,} ({r['miss_pct']:.2f}%)|{r['skipped_rankings']:,} / {r['rankings']:,} ({r['skipped_rankings_pct']:.2f}%)|{extra}|")
        say()
    say('Other relations 包括 Passes argument、Receives argument 和 Function reference。最后一行联合移除四种语义关系，只保留 Source-order proximity 和 Lexical containment。语义验证阶段仍然启用。')
    say()
    say('验证请求按每个仓库、每个配置的不同提示词计数。排序缺口按实际到达的排序事件计数。补齐判定会改变后续候选和迭代路径，当前缺口不能直接用作最终调用预算。')
    say()
    say('详细数据见 comparison.csv、pooled.csv、by-repository.csv 和 proxy-check.csv。未发起新的模型调用。')
