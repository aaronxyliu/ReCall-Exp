from evidence import *
import difflib
# Lexical review aids. Summaries are not the decision rule.
tok=re.compile(r'''//[^\n]*|/\*[\s\S]*?\*/|((?:'[^'\n\\]{0,180}'|"[^"\n\\]{0,180}"))|([a-zA-Z_$][\w$]*)|(\d+(?:\.\d+)?)|(=>|===|!==|\?\.|&&|\|\||[^\s])''')
skip=set("function void else var yield let this typeof const return undefined true false null new case switch number boolean string default exports module import class throw break static arguments from instanceof delete extends catch finally async await object Object Array interface".split())
def lex(code):
 out=[]
 for m in tok.finditer(code):
  text,name,num,other=m.groups()
  if text:out.append(text[1:-1])
  elif name:out.append(name)
  elif num:out.append(num)
  elif other:out.append(other)
 return out
def names(seq):return set(v for v in seq if len(v)>2 and v not in skip)
def tokens(seq):return ['_' if re.match('^[a-zA-Z_$]',v) and v not in skip and not (i and seq[i-1]=='.') else v for i,v in enumerate(seq) if v not in (';',)]
def features(a,b):
 u,v=lex(a),lex(b)
 shared=sorted(names(u)&names(v),key=lambda k:(-len(k),k))
 return shared
def desc(x):
 s,b=x['s'],x['b']
 A,B=[tokens(lex(z['code'])) for z in (s,b)]
 sim=difflib.SequenceMatcher(None,A[:650],B[:650],autojunk=False).ratio()
 def context(side):return features(s[side],b[side])
 a=features(s['code'],b['code'])
 return dict(sim=round(sim,3),common=a[:14],left=context('left')[:8],right=context('right')[:8])
def batch(sub):
 p=t/sub;S,B,L=[json.loads((p/(k+'.json')).read_bytes()) for k in ('source','bundle','links')]
 def spec(X):
  fs={f['id']:f for f in X['functions']}
  groups=collections.defaultdict(list);pos={}
  for f in fs.values():groups[f['unit']].append(f['id'])
  for g in groups.values():
   g.sort(key=lambda k:fs[k]['span'][0])
   for i,k in enumerate(g):pos[k]=i
  return fs,groups,pos
 sf,sg,si=spec(S);bf,bg,bi=spec(B);rev={v:k for k,v in L.items()}
 def nearby(fs,gs,pos,id):
  h=pos[id];return {pos[j]-h:j for j in gs[fs[id]['unit']][max(0,h-7):h+8] if j!=id}
 dic={}
 for row in jobs[sub]:
  a,b=row['source_id'],row['bundle_id'];r=cases[int(row['id'])-1]
  adj=nearby(sf,sg,si,a); adj2=nearby(bf,bg,bi,b)
  rr=desc(r)
  rr['neighbors']=[(i,j) for i,h in adj.items() for j,l in adj2.items() if L.get(l)==h]
  rr['parents']=[]
  for fs,id,links in [(sf,a,rev),(bf,b,L)]:
   parent=fs[id]['parent'];parents=[]
   while parent in fs:
    if parent in links:parents.append(links[parent])
    parent=fs[parent]['parent']
   rr['parents'].append(parents)
  rr['alignedParents']=any(L.get(x) in rr['parents'][1] for x in rr['parents'][0])
  dic[int(row['id'])]=rr
 return dic
if __name__=='__main__':
 cases=json.loads((t/'cases.json').read_bytes())
 from multiprocessing import get_context
 with concurrent.futures.ProcessPoolExecutor(4,mp_context=get_context('fork')) as ex:
  for group in ex.map(batch,jobs):
   for i,z in group.items():cases[i-1].update(z)
 (t/'review.json').write_text(json.dumps(cases))
