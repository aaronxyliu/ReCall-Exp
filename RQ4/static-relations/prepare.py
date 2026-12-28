"""From ReCall Exp, pass an empty temporary directory. Extract only pre-recovery inputs."""
import sys, time, json, hashlib, subprocess, concurrent.futures
from pathlib import Path
scratch = Path(sys.argv[1])
start = time.monotonic()
jobs = []
cohort = None
for name, size in [('terser',56333),('javascript-obfuscator',51609),('js-confuser',54233),('qualified',58128)]:
    data = Path('../ReCall Dataset') / (name+'-dataset')
    run = Path('results') / ('rq1-min1-qwen38-4090' if name=='qualified' else name+'-35-qwen38-min1-4090')
    entries = json.loads((data/'index.json').read_bytes())['subjects']
    ids = {e['subject'] for e in entries}
    if cohort is None: cohort = ids
    assert len(entries)==len(ids)==35 and cohort==ids
    total=0
    for e in entries:
        repo=e['subject']
        directory=run/repo
        key='records' if name=='qualified' else 'relations'
        labels=data/e[key]
        assert hashlib.sha256(labels.read_bytes()).hexdigest()==e[key+'SHA256']
        counts=json.loads((directory/'table-counts.json').read_bytes())
        gt=e['oneToOnePairs' if name=='qualified' else 'transferredPairs']
        assert counts['gt']==gt
        total+=gt
        jobs.append(dict(dataset=name,subject=repo,gt=gt,archive=str(directory/'evidence.tar.gz'),
                         labels=str(labels),labels_sha256=e[key+'SHA256'],expected_pog=counts.get('pog_correct',0)))
    assert total==size
(scratch/'jobs.json').write_text(json.dumps(jobs))
def extract(job):
    dst=scratch/job['dataset']/job['subject']
    dst.mkdir(exist_ok=True,parents=True)
    files=['./run/'+k+'.json' for k in ('source','bundle','sourceGraph','bundleGraph','anchors','resolved-config')]
    subprocess.run(['tar','-xzf',job['archive'],'-C',str(dst),*files],check=True)
    (dst/'job.json').write_text(json.dumps(job))
    print(job['dataset'],job['subject'],round(time.monotonic()-start,2),flush=True)
with concurrent.futures.ThreadPoolExecutor(5) as pool:
    list(pool.map(extract,jobs))
