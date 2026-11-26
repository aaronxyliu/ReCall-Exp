"""Run paired threshold-10/1 initial-anchor measurements, sequentially on all RQ1 subjects."""
import argparse,csv,json,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--out',type=Path,required=True)
 args=p.parse_args();out=args.out.resolve();out.mkdir(exist_ok=False,parents=True)
 archive=ROOT/'results/autodl-rq1-strict-2026-11-14/ReCall Exp/results'
 subjects=json.loads((ROOT/'RQ1/manifest.json').read_text())['subjects'];rows=[];started=time.time()
 def write(name,obj):(out/name).write_text(json.dumps(obj,indent=2)+'\n')
 for e in subjects:
  subject=e['subject'];dest=out/subject
  subprocess.run(['node','--max-old-space-size=4096',str(ROOT/'scripts/rq1/pog-size-sensitivity.mjs'),str(archive),subject,str(dest)],check=True)
  row=json.loads((dest/'comparison.json').read_text());assert row['denominator']==e['pairs'];rows.append(row)
  write('progress.json',{'completed':len(rows),'total':len(subjects),'elapsedSeconds':time.time()-started,'subjects':[r['subject'] for r in rows]})
 def aggregate(rs,threshold,stage):
  records=[next(v for v in r['variants'] if v['threshold']==threshold)[stage] for r in rs]
  keys=['total','correct','wrong','unassessed','assessed','correctTargets','crossLibrary']
  d={k:sum(r[k] for r in records) for k in keys};den=sum(r['denominator'] for r in rs)
  d.update(denominator=den,precision=d['correct']/d['assessed'] if d['assessed'] else None,recoveryRate=d['correctTargets']/den,CLMR=d['crossLibrary']/d['assessed'] if d['assessed'] else None)
  return d
 result={'completedRepositories':len(rows),'elapsedSeconds':time.time()-started,'thresholds':{str(t):{stage:aggregate(rows,t,stage) for stage in ['raw','initial','addedVs10','removedVs10']} for t in [10,1]},'byBundler':{g:{str(t):aggregate([r for r in rows if r['subject'].split('/')[0]==g],t,'initial') for t in [10,1]} for g in sorted({r['subject'].split('/')[0] for r in rows})}}
 write('summary.json',result)
 with (out/'repo-results.csv').open('w') as f:
  fields=['subject','threshold','total','correct','wrong','unassessed','precision','recoveryRate','CLMR'];w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
  for r in rows:
   for v in r['variants']:w.writerow({k:({'subject':r['subject'],'threshold':v['threshold']}|v['initial'])[k] for k in fields})
 with (out/'library-results.csv').open('w') as f:
  fields=['subject','library','threshold','total','correct','wrong','unassessed','precision'];w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
  for r in rows:
   for v in r['variants']:
    for lib,d in v['initial']['byLibrary'].items():w.writerow(dict(subject=r['subject'],library=lib,threshold=v['threshold'],**d,precision=d['correct']/(d['correct']+d['wrong']) if d['correct']+d['wrong'] else None))
 print(json.dumps(result['thresholds'],indent=2))
if __name__=='__main__':main()
