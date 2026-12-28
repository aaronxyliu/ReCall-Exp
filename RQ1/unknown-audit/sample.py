import sys,json,tarfile,hashlib,collections,csv,concurrent.futures,random
from pathlib import Path
tmp=Path(sys.argv[1]); out=Path(__file__).resolve().parent
arc=Path('results/rq1-min1-qwen38-4090')
data=Path('../ReCall Dataset/qualified-dataset')
stages={'pog-anchor':'POG','ast-recovered':'AST','model-recovered':'LLM'}
sha=lambda b:hashlib.sha256(b).hexdigest()
expected={name.removeprefix('./'):h for h,name in (x.split() for x in (arc/'evidence.sha256').read_text().splitlines())}
def loc(x):
 a,s=x.rsplit('@',1);return a,tuple(map(int,s.split('-')))
def one(j):
 sub=j['subject'];p=tmp/sub;p.mkdir(parents=True,exist_ok=True)
 truth=data/j['records'];assert sha(truth.read_bytes())==j['recordsSHA256']
 gt={}
 for g in json.loads(truth.read_bytes())['pairs']:
  a,span=loc(g['source']);gt[loc(g['bundled'])]=(g['library'],a.rsplit('#',1)[1],span)
 known=set(gt.values());assert len(gt)==j['oneToOnePairs']
 ar=arc/sub/'evidence.tar.gz';assert sha(ar.read_bytes())==expected[str(ar.relative_to(arc))]
 needed={'./run/'+k+'.json' for k in ('source','bundle','recovery')}
 with tarfile.open(ar,'r|gz') as f:
  for m in f:
   if m.name in needed:
    (p/Path(m.name).name).write_bytes(f.extractfile(m).read());needed.remove(m.name)
    if not needed:break
 assert not needed
 S,B,R=[json.loads((p/(k+'.json')).read_bytes()) for k in ('source','bundle','recovery')]
 hashes={u['id']:sha(u['code'].encode()) for u in S['units']}
 s={f['id']:(f['library']['name'],hashes[f['unit']],tuple(f.get('codeSpan',f['span']))) for f in S['functions']}
 b={f['id']:(f['unit'],tuple(f.get('codeSpan',f['span']))) for f in B['functions']}
 truthids={v:k for k,v in s.items() if v in known}
 mapped={k:truthids[gt[v]] for k,v in b.items() if v in gt and gt[v] in truthids}
 assert len(mapped)==len(gt)
 (p/'links.json').write_text(json.dumps(mapped))
 pool=[]; stats=collections.Counter()
 for r in R['promotions']:
  i,h=r['sourceId'],r['bundleId'];a=stages[r['kind']]
  z='tp' if gt.get(b[h])==s[i] else 'fp' if s[i] in known or b[h] in gt else 'unknown'
  stats[(a,z)]+=1
  if z=='unknown':pool.append((a,sub,i,h))
 assert len(set(pool))==len(pool)
 return pool,stats
def save(name,fields,rows):
 with (out/name).open('w') as f:
  w=csv.writer(f,lineterminator='\n');w.writerow(fields);w.writerows(rows)
if __name__=='__main__':
 jobs=json.loads((data/'index.json').read_bytes())['subjects']
 pop=[];c=collections.Counter()
 with concurrent.futures.ProcessPoolExecutor(4) as ex:
  for pool,stats in ex.map(one,jobs):pop.extend(pool);c.update(stats)
 print(c,flush=True)
 assert len(pop)==11351 and len(jobs)==35
 rng=random.Random(42);sample=[]
 for k,n,N in [('POG',194,5493),('AST',98,2785),('LLM',108,3073)]:
  rows=sorted(r for r in pop if r[0]==k);assert len(rows)==N
  sample+=rng.sample(rows,n)
 rng.shuffle(sample)
 save('counts.csv',['stage','TP','FP','unknown'],[[k,*[c[k,x] for x in ('tp','fp','unknown')]] for k in stages.values()])
 save('sample.csv',['id','stage','subject','source_id','bundle_id'],[[i,*v] for i,v in enumerate(sample,1)])
 print(len(set(x[1] for x in sample)),len(set(sample)))
