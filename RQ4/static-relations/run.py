import sys,json,subprocess,time,concurrent.futures
from pathlib import Path
here=Path(__file__).resolve().parent
root=Path(sys.argv[1])
jobs=json.loads((root/'jobs.json').read_text())
start=time.monotonic()
def work(job):
    path=root/job['dataset']/job['subject']
    t=time.monotonic()
    p=subprocess.run(['node','--max-old-space-size=4700',here/'static.mjs',path],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    if p.returncode:
        (path/'error.txt').write_text(p.stdout)
        print('ERROR',path,p.stdout[-550:],flush=True)
        return False
    seconds=time.monotonic()-t
    (path/'time.json').write_text(json.dumps(seconds))
    print(job['dataset'],job['subject'],round(seconds,2),round(time.monotonic()-start,2),flush=True)
    return True
# Stagger the high-memory subjects.
jobs.sort(key=lambda e:-e['gt'])
jobs=[job for pair in zip(jobs[:70],jobs[70:]) for job in pair]
with concurrent.futures.ThreadPoolExecutor(int(sys.argv[2])) as pool:
    done=list(pool.map(work,jobs))
print('Batch',sum(done),'/',len(jobs),'seconds',time.monotonic()-start,flush=True)
assert all(done)
