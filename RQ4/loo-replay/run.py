import sys,subprocess,json,time,concurrent.futures
from pathlib import Path
t=Path(sys.argv[1])
mode=sys.argv[2]
here=Path(__file__).resolve().parent
jobs=json.loads((t/'jobs.json').read_text())
start=time.monotonic()
def execute(j):
    path=t/j['dataset']/j['subject']
    p=subprocess.run(['node','--max-old-space-size=4700',here/(mode+'.mjs'),path,t],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    if p.returncode:
        (path/(mode+'-error.log')).write_text(p.stdout)
        print('ERROR',path,p.stdout[-360:],flush=True)
    else:print(j['dataset'],j['subject'],round(time.monotonic()-start,3),flush=True)
    return p.returncode==0
jobs.sort(key=lambda j:-j['gt'])
jobs=[j for pair in zip(jobs[:52],jobs[52:104]) for j in pair]+jobs[104:]
with concurrent.futures.ThreadPoolExecutor(int(sys.argv[3])) as pool: done=list(pool.map(execute,jobs))
print(mode,sum(done),len(done),time.monotonic()-start)
assert all(done)
