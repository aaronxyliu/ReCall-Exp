"""Summarize the fixed, individually reviewed sample. No model calls."""
import csv, json, hashlib, sys, math, html
from pathlib import Path
from collections import Counter
D=Path(__file__).resolve().parent
def read(name):
 with (D/name).open() as s:return list(csv.DictReader(s))
def save(name,rows):
 with (D/name).open('w',encoding='utf-8-sig') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
def pct(v):return round(v*100,6)
assert hashlib.sha256((D/'sample.csv').read_bytes()).hexdigest()=='a12013db48e18b956a0cae9ce47272cd5432db3ceece3d51d8c3dc662521d37d'
r=read('sample.csv');notes=(D/'review.txt').read_text().splitlines()
assert len(notes)==len(r)==400 and len(set((x['subject'],x['bundle_id']) for x in r))==400
labels={'C':'判对','F':'判错','U':'证据不足'}
for i,(a,note) in enumerate(zip(r,notes),1):
 assert int(a['id'])==i and note[0] in labels
 a.update(decision=note[0],rationale=note[2:])
def summarize(stage,N,tp,fp,counts,correct,high,var):
 m=N+tp+fp; n=sum(counts.values())
 h=1.95996398454*math.sqrt(var)
 return dict(stage=stage,sample=n,correct=counts['C'],incorrect=counts['F'],unresolved=counts['U'],unknown=N,
             sample_weighted_pct=pct(correct/N),sample_lo_pct=pct((correct-h)/N),sample_hi_pct=pct((correct+h)/N),
             assessed_tp=tp,assessed_fp=fp,assessed_precision_pct=pct(tp/(tp+fp)),all_predictions=m,
             estimated_precision_pct=pct((tp+correct)/m),lo_pct=pct((tp+correct-h)/m),hi_pct=pct((tp+correct+h)/m),
             if_unresolved_correct_pct=pct((tp+high)/m),delta_pp=pct((tp+correct)/m-tp/(tp+fp)))
stats=[];totals=Counter();cases=Counter()
for entry in read('counts.csv'):
 k=entry['stage'];N,tp,fp=map(int,[entry['unknown'],entry['TP'],entry['FP']])
 cnt=Counter(x['decision'] for x in r if x['stage']==k); n=sum(cnt.values())
 assert n=={'POG':194,'AST':98,'LLM':108}[k]
 q=cnt['C']/n
 vals=dict(N=N,tp=tp,fp=fp,correct=N*q,high=N*(cnt['C']+cnt['U'])/n,var=N*N*(1-n/N)*q*(1-q)/(n-1))
 stats.append(summarize(k,counts=cnt,**vals));totals.update(vals);cases.update(cnt)
stats.append(summarize('Overall',counts=cases,**totals))
assert [totals[k] for k in ('N','tp','fp')]==[11351,53516,3005]
save('precision.csv',stats)
for a in stats:print(a)
if len(sys.argv)<2:sys.exit()
evidence=json.loads((Path(sys.argv[1])/'review.json').read_bytes())
assert len(evidence)==len(r)
rows=[];blocks=[]
esc=html.escape
for a,x in zip(r,evidence):
 assert int(a['id'])==x['id']
 row={k:a[k] for k in ('id','stage','decision','rationale','subject')}
 row.update(library=x['lib'],source_file=x['file'],source_function=x['s']['name'],bundle_function=x['b']['name'],source_id=a['source_id'],bundle_id=a['bundle_id'])
 rows.append(row)
 def code(z):
  y=x[z];return '<div><h4>'+('库源码' if z=='s' else 'Bundle')+'</h4><pre>'+esc(y['left'])+'\n<mark>'+esc(y['code'])+'</mark>\n'+esc(y['right'])+'</pre><small>'+esc(a['source_id' if z=='s' else 'bundle_id'])+'</small></div>'
 blocks.append(f"""<details data-stage="{a['stage']}" data-d="{a['decision']}"><summary><b>#{int(a['id']):03}</b> <strong>{labels[a['decision']]}</strong> · {a['stage']} · {esc(x['lib'])} · {esc(x['file'])}</summary><section><p>{esc(a['subject'])}</p><p>{esc(a['rationale'])}</p><article>{code('s')}{code('b')}</article></section></details>""")
save('audit.csv',rows)
save('exceptions.csv',[x for x in rows if x['decision']!='C'])
doc="""<!doctype html><html lang="zh"><meta charset="UTF-8"><title>ReCall · RQ1 匹配复核</title>
<style>body{font:15px/1.55 system-ui;color:#19324a;margin:3% auto;max-width:1180px;padding:0 3%}h1{letter-spacing:-.8px}summary{cursor:pointer;padding:11px 0;overflow-wrap:anywhere}strong{color:#11745b}details[data-d=F] strong{color:#ba3620}details[data-d=U] strong{color:#966002}details{border-bottom:1px solid #d2dce7}nav{position:sticky;top:0;padding:14px 4px;background:#f1f6fc}input,select{font:inherit;padding:4px;border:1px solid #aabed0;border-radius:4px}article{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(390px,100%),1fr));gap:18px}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f3f6fa;padding:14px;max-height:450px;overflow:auto}mark{color:#142a41;background:#ffeeb6}small{overflow-wrap:anywhere}h4{margin:0}</style>
<h1>ReCall · RQ1 双端未标注预测</h1><p>400 对分层样本 · 随机种子 42 · AI 辅助复核，无独立人工标注。展开条目可查看判断理由。黄色标注待核对的函数，前后为局部上下文。方法定义与函数跨度可能重叠。</p>
<nav><select id="stage"><option value="">全部阶段</option><option>POG</option><option>AST</option><option>LLM</option></select>
<select id="decision"><option value="">全部判断</option><option value="F">判错</option><option value="U">证据不足</option><option value="C">判对</option></select>
<input type="search" id="kw" placeholder="编号、库、仓库或理由"> <span id="num">400 对</span></nav>""" + '\n'.join(blocks) + """
<script>const byId=id=>document.getElementById(id);function render(){let n=0;const s=byId('stage').value,d=byId('decision').value,k=byId('kw').value.toLowerCase();for(let x of document.querySelectorAll('details')){x.hidden=!!((s&&x.dataset.stage!==s)||(d&&x.dataset.d!==d)||![...x.querySelectorAll('summary,p')].some(p=>p.textContent.toLowerCase().includes(k)));if(!x.hidden)n++}byId('num').textContent=n+' 对'}document.querySelector('nav').addEventListener('input',render);</script></html>"""
(D/'review.html').write_text(doc)
