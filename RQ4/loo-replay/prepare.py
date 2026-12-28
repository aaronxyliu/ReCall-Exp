import csv,hashlib,concurrent.futures,time,json,sys,subprocess
from pathlib import Path
t=Path(sys.argv[1])
start=time.monotonic()
jobs=[]
for ds,n in [('terser',56333),('javascript-obfuscator',51609),('js-confuser',54233)]:
    data=Path('../ReCall Dataset')/(ds+'-dataset')
    entries=json.loads((data/'index.json').read_bytes())['subjects']
    assert len(entries)==len({e['subject'] for e in entries})==35
    assert sum(e['transferredPairs'] for e in entries)==n
    for e in entries:
        s=e['subject']
        arc=Path('results')/(ds+'-35-qwen38-min1-4090')/s/'evidence.tar.gz'
        labels=data/e['relations']
        assert hashlib.sha256(labels.read_bytes()).hexdigest()==e['relationsSHA256']
        jobs.append(dict(dataset=ds,subject=s,gt=e['transferredPairs'],archive=str(arc),truth=str(labels),truth_sha256=e['relationsSHA256']))
def extract(j):
    dst=t/j['dataset']/j['subject']
    dst.mkdir(parents=True,exist_ok=True)
    arc=Path(j['archive'])
    files=['./run/'+n+'.json' for n in ('source','bundle','sourceGraph','bundleGraph','anchors','recovery')]
    counts=json.loads((arc.parent/'table-counts.json').read_text())
    if counts.get('physical_validation_requests',0) or counts.get('embedding_ms',0):
        files.append('./run/model-cache/')
    subprocess.run(['tar','-xzf',arc,'-C',dst,*files],check=True)
    (dst/'job.json').write_text(json.dumps(j))
    print(j['dataset'],j['subject'],round(time.monotonic()-start,2),flush=True)
(t/'jobs.json').write_text(json.dumps(jobs))
with concurrent.futures.ThreadPoolExecutor(5) as pool:list(pool.map(extract,jobs))
