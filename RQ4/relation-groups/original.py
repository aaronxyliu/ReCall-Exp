"""Prepare the untransformed control as a separate cache pool."""
from pathlib import Path
import sys,hashlib,json,subprocess,time,concurrent.futures
t=Path(sys.argv[1])
data=Path('../ReCall Dataset/qualified-dataset')
arc=Path('results/rq1-min1-qwen38-4090')
hashes={name.removeprefix('./'):h for h,name in (x.split() for x in (arc/'evidence.sha256').read_text().splitlines())}
jobs=[]
for e in json.loads((data/'index.json').read_bytes())['subjects']:
    s=e['subject']
    truth=data/e['records']
    assert hashlib.sha256(truth.read_bytes()).hexdigest()==e['recordsSHA256']
    jobs.append(dict(dataset='qualified',subject=s,gt=e['oneToOnePairs'],archive=str(arc/s/'evidence.tar.gz'),truth=str(truth),truth_sha256=e['recordsSHA256']))
assert len(jobs)==35 and sum(j['gt'] for j in jobs)==58128
(t/'jobs.json').write_text(json.dumps(jobs))
def extract(j):
    path=t/j['dataset']/j['subject']
    path.mkdir(parents=True,exist_ok=True)
    f=Path(j['archive'])
    assert hashlib.sha256(f.read_bytes()).hexdigest()==hashes[str(f.relative_to(arc))]
    files=['./run/'+k+'.json' for k in ('source','bundle','sourceGraph','bundleGraph','anchors','recovery')]
    count=json.loads((f.parent/'table-counts.json').read_bytes())
    if count.get('physical_validation_requests') or count.get('embedding_ms'):files.append('./run/model-cache/')
    subprocess.run(['tar','-xzf',f,'-C',path,*files],check=True)
    (path/'job.json').write_text(json.dumps(j))
    print(j['subject'],flush=True)
with concurrent.futures.ThreadPoolExecutor(3) as pool:list(pool.map(extract,jobs))
