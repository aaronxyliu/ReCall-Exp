"""Offline pooled original-function POG collision experiment; thresholds >=1 and >=10."""
from pathlib import Path
from collections import Counter,defaultdict
import argparse,csv,hashlib,json,subprocess,time
p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);a=p.parse_args();root=a.root.resolve();started=time.time()
script=Path(__file__).with_name('extract.mjs');m=json.loads((root/'downloads.json').read_text());selected=[];exclusions=[];functions=[];seen={}
def write(name,data):(root/name).write_text(json.dumps(data,indent=2)+'\n')
for index,r in enumerate(m['candidates']):
 if len(selected)==40:break
 if r['status']!='downloaded':exclusions.append(r);continue
 if r['sha256'] in seen:exclusions.append(r|{'reason':'Byte-identical distribution alias of '+seen[r['sha256']]});continue
 dest=root/'features'/f"{r['rank']}.json"
 if not dest.exists():subprocess.run(['node','--max-old-space-size=8192',str(script),str(root),str(index)],check=True)
 f=json.loads(dest.read_text());assert f['assetSHA256']==r['sha256']
 if not f['functions']:exclusions.append(r|{'reason':'No inventoried function definitions.','diagnostics':f['diagnostics']});continue
 seen[r['sha256']]=r['library'];selected.append(r|{'functionCount':len(f['functions']),'extractionSeconds':f['seconds'],'diagnostics':f['diagnostics']});functions+=f['functions']
 write('progress.json',{'selected':len(selected),'target':40,'functions':len(functions),'lastLibrary':r['library'],'elapsedSeconds':time.time()-started})
assert len(selected)==40,f'Only {len(selected)} eligible libraries; need more candidate downloads'
assert len({f['id'] for f in functions})==len(functions)
write('selection.json',{'policy':m['policy'],'libraries':selected,'exclusions':exclusions})
write('functions.json',functions)
rows=[];summary={};witnesses={}
for threshold in [1,10]:
 eligible=[f for f in functions if f['pogHash'] and f['propertyOperations']>=threshold]
 groups=defaultdict(list)
 for f in eligible:groups[f['pogHash']].append(f)
 n=len(eligible);pairs=sum(len(g)**2 for g in groups.values());cross=sum(len(g)**2-sum(v*v for v in Counter(f['library'] for f in g).values()) for g in groups.values())
 unique=sum(len(g) for g in groups.values() if len(g)==1);ambiguous=n-unique
 cross_funcs=sum(len(g) for g in groups.values() if len({f['library'] for f in g})>1)
 result={'threshold':threshold,'eligibleFunctions':n,'distinctFingerprints':len(groups),'globallyUniqueFunctions':unique,'globalUniqueFraction':unique/n if n else None,'ambiguousFunctions':ambiguous,'ambiguousFunctionFraction':ambiguous/n if n else None,'crossLibraryAmbiguousFunctions':cross_funcs,'crossLibraryAmbiguousFraction':cross_funcs/n if n else None,'allEqualFingerprintPairsIncludingSelf':pairs,'correctSelfPairs':n,'falseOriginPairs':pairs-n,'crossLibraryFalsePairs':cross,'withinLibraryFalsePairs':pairs-n-cross,'allCandidateExactOriginPrecision':n/pairs if pairs else None,'allCandidateCLMR':cross/pairs if pairs else None,'maxCandidateFunctions':max(map(len,groups.values()),default=0),'policy':'Query each eligible original definition against the identical pooled reference corpus; all equal hashes are candidates. Only its own function ID is its exact origin. No greedy assignment or tie-breaking; no minification or transformation.'}
 summary[str(threshold)]=result
 for lib in selected:
  name=lib['library'];fs=[f for f in eligible if f['library']==name];libpairs=sum(len(groups[f['pogHash']]) for f in fs);libcross=sum(sum(c['library']!=name for c in groups[f['pogHash']]) for f in fs)
  rows.append({'library':name,'version':lib['version'],'threshold':threshold,'totalFunctions':lib['functionCount'],'eligibleFunctions':len(fs),'globallyUniqueFunctions':sum(len(groups[f['pogHash']])==1 for f in fs),'crossLibraryAmbiguousFunctions':sum(len({c['library'] for c in groups[f['pogHash']]})>1 for f in fs),'equalFingerprintCandidatePairs':libpairs,'crossLibraryFalsePairs':libcross,'allCandidateExactOriginPrecision':len(fs)/libpairs if libpairs else None})
 witnesses[str(threshold)]=[{'pogHash':h,'size':len(g),'libraries':dict(Counter(f['library'] for f in g)),'exampleDefinitions':g[:12]} for h,g in sorted(groups.items(),key=lambda x:-len(x[1]))[:20]]
 write(f'threshold-{threshold}-groups.json',[{'pogHash':h,'functionIds':[f['id'] for f in g]} for h,g in groups.items()])
implementation=[Path(__file__),script,script.parents[3]/'ReCall/components/pog/index.mjs',script.parents[3]/'ReCall/src/analysis/measure.mjs',script.parents[3]/'ReCall/vendor/debun/fingerprint-collector/pog-generator.js',script.parents[3]/'ReCall/vendor/debun/fingerprint-collector/hash-function.js']
result={'libraries':40,'totalFunctions':len(functions),'fingerprintedFunctions':sum(bool(f['pogHash']) for f in functions),'featureExtractionFailures':sum(not f['pogHash'] for f in functions),'zeroPropertyOperationFunctions':sum(f['propertyOperations']==0 for f in functions),'thresholds':summary,'elapsedSeconds':time.time()-started,'scriptAndImplementationSHA256':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in implementation}}
write('summary.json',result);write('collision-witnesses.json',witnesses)
with (root/'library-results.csv').open('w') as file:
 w=csv.DictWriter(file,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
print(json.dumps(result,indent=2))
