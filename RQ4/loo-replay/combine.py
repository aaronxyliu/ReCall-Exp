"""Pool exact cache entries. Fit a separate non-LLM sensitivity model per condition."""
import json,numpy as np,sys,collections
from pathlib import Path
t=Path(sys.argv[1])
jobs=json.loads((t/'jobs.json').read_bytes())
data=collections.defaultdict(dict)
owners=collections.defaultdict(set)
vectors={}; verdicts={}
for j in jobs:
    ds,s=j['dataset'],j['subject']
    a=json.loads((t/ds/s/'cache.json').read_bytes())
    for h,f,i in a['embeddings']:vectors.setdefault(h,[ds+'/'+s+'/run/model-cache/embed/'+f,i])
    for h,v in a['chat']:
        if verdicts.setdefault(h,v)!=v:verdicts[h]=None
    for h,*row in a['rows']:
        data[ds][h]=row
        owners[ds,h].add(s)
print('Embeddings',len(vectors),'chat',len(verdicts),'conflicts',sum(v is None for v in verdicts.values()),flush=True)
(t/'shared.json').write_text(json.dumps(dict(vectors=vectors,verdicts=verdicts),separators=(',',':')))
def fit(x,y):
    w=np.zeros(x.shape[1])
    for i in range(25):
        p=1/(1+np.exp(-np.clip(np.einsum('ij,j->i',x,w),-60,60)))
        z=np.linalg.solve(np.einsum('ij,i,ik->jk',x,p*(1-p),x)+np.eye(len(w)),np.einsum('ij,i->j',x,p-y)+w)
        w-=z
        assert np.isfinite(w).all()
        if np.linalg.norm(z)<1e-7:break
    return w
folds={s:i%5 for i,s in enumerate(sorted({j['subject'] for j in jobs}))}
audit={}
for ds,tab in data.items():
    keys=[h for h in tab if verdicts[h]]
    xy=np.array([tab[h] for h in keys],dtype=float);x,y=xy[:,1:],xy[:,0]
    pred=np.empty(len(y));weights=[]
    for fold in range(5):
        test=np.array([folds[min(owners[ds,h])]==fold for h in keys])
        train=np.array([all(folds[s]!=fold for s in owners[ds,h]) for h in keys])
        assert not np.any(train&test)
        w=fit(x[train],y[train]);pred[test]=(np.einsum('ij,j->i',x[test],w)>0)
        weights.append(w.tolist())
    audit[ds]=dict(n=len(y),agreement=float(np.mean(pred==y)),actual_yes=int(y.sum()),pred_yes=int(pred.sum()),true_yes=int(np.dot(y,pred)))
    (t/(ds+'-weights.json')).write_text(json.dumps({s:weights[i] for s,i in folds.items()}))
    print(ds,audit[ds],flush=True)
(t/'audit.json').write_text(json.dumps(audit,indent=2))
