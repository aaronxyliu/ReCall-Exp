from pathlib import Path
import sys,csv,json,collections,concurrent.futures,re
d=Path(__file__).resolve().parent
t=Path(sys.argv[1])
jobs=collections.defaultdict(list)
for r in csv.DictReader(open(d/'sample.csv')):jobs[r['subject']].append(r)
def one(sub):
 p=t/sub
 S,B,L=[json.loads((p/(k+'.json')).read_bytes()) for k in ('source','bundle','links')]
 records=[]
 def spec(X):
  fs={f['id']:f for f in X['functions']};units={u['id']:u['code'].encode('utf-16-le') for u in X['units']}
  groups=collections.defaultdict(list);pos={}
  for f in fs.values():groups[f['unit']].append(f['id'])
  for g in groups.values():
   g.sort(key=lambda k:fs[k]['span'][0])
   for i,k in enumerate(g):pos[k]=i
  return fs,units,groups,pos
 sf,su,sg,si=spec(S);bf,bu,bg,bi=spec(B)
 def file(f):return f['file'].split('/reference/')[-1].split('/',1)[-1]
 rev={v:k for k,v in L.items()}
 def body(k,fs,us,gs,idx,links):
  x=fs[k];a,b=x['span'];u=us[x['unit']];g=gs[x['unit']];i=idx[k]
  def context(a,b):return u[2*max(0,a):2*b].decode('utf-16-le',errors='replace')
  def snippet(j):
   z=fs[j];return [idx[j],z['name'],z['code'][:120],j in links]
  parent=x['parent'];parents=[]
  while parent in fs:
   parents.append(snippet(parent));parent=fs[parent]['parent']
  return dict(code=x['code'],name=x['name'],left=context(a-270,a),right=context(b,b+225),i=i,count=len(g),prev=[snippet(j) for j in g[max(0,i-3):i]],next=[snippet(j) for j in g[i+1:i+4]],parent=parents[:3],gtunit=sum(j in links for j in g))
 for r in jobs[sub]:
  k=r['source_id'];j=r['bundle_id'];x=sf[k];y=bf[j]
  rec=dict(id=int(r['id']),lib=x['library']['name'],file=file(x),s=body(k,sf,su,sg,si,rev),b=body(j,bf,bu,bg,bi,L))
  rec['allfiles']=len(sg);rec['samecode']=[(z['library']['name'],file(z),si[z['id']]) for z in sf.values() if z['code']==x['code'] and z['id']!=k][:10]
  rec['otherbundle']=sum(z['code']==y['code'] for z in bf.values())-1
  records.append(rec)
 return records
if __name__=='__main__':
 with concurrent.futures.ProcessPoolExecutor(4) as ex:r=sorted(sum(ex.map(one,jobs),[]),key=lambda r:r['id'])
 (t/'cases.json').write_text(json.dumps(r))
 print(collections.Counter(x['lib'] for x in r))
 for x in r[:12]:
  s=x['s'];b=x['b'];print(x['id'],x['lib'],x['file'],s['i'],s['count'],s['gtunit'],b['i'],b['gtunit'],len(x['samecode']),x['otherbundle'],repr(s['code'][:75]),repr(b['code'][:75]))
