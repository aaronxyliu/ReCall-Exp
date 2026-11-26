"""Separate repeated definition text from text-distinct fingerprint collisions."""
from pathlib import Path
from collections import defaultdict,Counter
import argparse,hashlib,json
p=argparse.ArgumentParser();p.add_argument('root',type=Path);a=p.parse_args();root=a.root
fs=json.loads((root/'functions.json').read_text());sel=json.loads((root/'selection.json').read_text())['libraries'];code={}
for lib in sel:code[lib['library']]=(root/lib['file']).read_bytes().decode('utf8').encode('utf-16-le')
for f in fs:
 start,end=f.get('codeSpan',f['span']);f['textSHA256']=hashlib.sha256(code[f['library']][2*start:2*end]).hexdigest()
result={}
for t in [1,10]:
 groups=defaultdict(list)
 for f in fs:
  if f['pogHash'] and f['propertyOperations']>=t:groups[f['pogHash']].append(f)
 identical=identicalcross=textdifferent=0;allpairs=correctlib=0
 for g in groups.values():
  bodies=Counter(f['textSHA256'] for f in g);libbody=Counter((f['library'],f['textSHA256']) for f in g)
  identical+=sum(n*(n-1) for n in bodies.values())
  identicalcross+=sum(n*n for n in bodies.values())-sum(n*n for n in libbody.values())
  if len(bodies)>1:textdifferent+=len(g)
  # Actual library-scoped reference uniqueness before cross-library admission:
  # every singleton library supplies one candidate to every query in this hash group.
  libs=Counter(f['library'] for f in g);singletons=sum(n==1 for n in libs.values())
  allpairs+=len(g)*singletons;correctlib+=singletons
 result[str(t)]={'falseOriginPairsWithIdenticalDefinitionText':identical,'crossLibraryPairsWithIdenticalDefinitionText':identicalcross,'functionsInBucketsWithDifferentDefinitionTexts':textdifferent,'libraryScopedUniqueReferenceProposals':allpairs,'correctSelfPairsUnderLibraryScopedUniqueness':correctlib,'libraryScopedProposalExactOriginPrecision':correctlib/allpairs if allpairs else None}
(root/'duplicate-text-diagnostics.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
