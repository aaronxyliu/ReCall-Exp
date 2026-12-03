"""Sequential warmed local Figure 5 evaluation on the supplied frozen pair set."""
import csv
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import time
import urllib.request

ROOT=Path(__file__).resolve().parent
BINARY=Path('/root/autodl-tmp/funcpair/llama.cpp/build/bin/llama-server')
URL='http://127.0.0.1:18409'
def load(p):return json.loads(p.read_bytes())
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as stream:
        for block in iter(lambda:stream.read(4<<20),b''):h.update(block)
    return h.hexdigest()
def predict(system,user):
    body=dict(messages=[dict(role='system',content=system),dict(role='user',content=user)],temperature=0,seed=42,max_tokens=384,
              stream=False,cache_prompt=False,chat_template_kwargs=dict(enable_thinking=False))
    req=urllib.request.Request(URL+'/v1/chat/completions',json.dumps(body).encode(),{'Content-Type':'application/json'})
    start=time.perf_counter()
    with urllib.request.urlopen(req,timeout=300) as resp:result=json.load(resp)
    latency=time.perf_counter()-start
    message=result['choices'][0]['message']
    if message.get('reasoning_content'):raise RuntimeError('Unexpected reasoning output')
    return message['content'].strip(),latency,result['usage']
def evaluate(model,rows,system):
    key=model['id'];folder=Path('/root/autodl-tmp/funcpair') if key in ('mellum','gemma') else Path('/root/funcpair-small')
    gguf=folder/(key+'.gguf')
    output=ROOT/(key+'.csv')
    done=[]
    if output.exists():
        with output.open() as f:done=list(csv.DictReader(f))
    assert [r['pair_id'] for r in done]==[r['pair_id'] for r in rows[:len(done)]]
    if len(done)==len(rows):return
    assert sha(gguf)==model['sha256']
    args=[str(BINARY),'-m',str(gguf),'-ngl','all','-c','32768','-np','1','--reasoning','off','--no-cache-prompt','--cache-ram','0','--host','127.0.0.1','--port','18409']
    print(key,'starting',len(done),'of',len(rows),flush=True)
    with (ROOT/(key+'.server.log')).open('a') as log:
        server=subprocess.Popen(args,stdout=log,stderr=subprocess.STDOUT)
        try:
            for _ in range(180):
                if server.poll() is not None:raise RuntimeError(f'{key} failed to start. See model server log.')
                try:
                    with urllib.request.urlopen(URL+'/health',timeout=2) as r:
                        if json.load(r).get('status')=='ok':break
                except OSError:pass
                time.sleep(1)
            else:raise TimeoutError('llama-server health')
            gpu=subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.used,driver_version','--format=csv'],text=True)
            (ROOT/(key+'.gpu.csv')).write_text(gpu)
            (ROOT/(key+'.deployment.json')).write_text(json.dumps(dict(bytes=gguf.stat().st_size,sha256=model['sha256'],command=args),indent=2)+'\n')
            predict(system,rows[0]['input'])
            with output.open('a',newline='',buffering=1) as stream:
                writer=csv.writer(stream)
                if not done and not stream.tell():writer.writerow(['pair_id','outcome','seconds','verdict','prompt_tokens','completion_tokens'])
                for n,row in enumerate(rows[len(done):],len(done)+1):
                    verdict,elapsed,usage=predict(system,row['input'])
                    assert type(row['match']) is bool
                    outcome=('TP' if verdict=='T' else 'FN') if row['match'] else ('FP' if verdict=='T' else 'TN')
                    if verdict not in ('T','F'):
                        with (ROOT/(key+'-invalid.jsonl')).open('a') as bad:
                            bad.write(json.dumps(dict(pair_id=row['pair_id'],output=verdict))+'\n')
                    writer.writerow([row['pair_id'],outcome,f'{elapsed:.6f}',verdict if verdict in ('T','F') else 'INVALID',usage['prompt_tokens'],usage['completion_tokens']])
                    if n%500==0:print(key,n,'/',len(rows),flush=True)
        finally:
            server.terminate()
            server.wait(timeout=120)
    print(key,'finished',flush=True)
def main():
    data=load(ROOT.parent/'manifest.json')
    sample=ROOT.parent/'evaluation.jsonl.gz'
    meta=next(f for f in data['files'] if f['file']==sample.name)
    assert sha(sample)==meta['sha256']
    with gzip.open(sample,'rt') as f:rows=[json.loads(line) for line in f]
    assert len(rows)==meta['rows']
    system=(ROOT/'prompt.txt').read_text()
    protocol=load(ROOT/'protocol.json')
    assert hashlib.sha256(system.encode()).hexdigest()==protocol['systemPromptSHA256']==data['system_prompt_sha256']
    for model in protocol['modelsInExecutionOrder']:evaluate(model,rows,system)
if __name__=='__main__':main()
