"""Repeat incomplete or unparseable primary replies with a larger output budget."""
import gzip
import json
from urllib.request import Request, urlopen
from urllib.error import URLError
import subprocess
import time
from replay import ROOT, save, digest

def main():
    p=json.loads((ROOT/'protocol.json').read_text())
    with gzip.open(ROOT/'false-pairs.jsonl.gz','rt') as f:cases={r['pair_id']:r for r in map(json.loads,f)}
    rows=[json.loads(s) for s in (ROOT/'explanations.jsonl').read_text().splitlines()]
    assert len(rows)==532 and {r['pair_id'] for r in rows}==set(cases)
    pending=[r for r in rows if r['raw_response']['choices'][0]['finish_reason']=='length' or not r['explanation'] or r['replay_verdict']=='invalid']
    out=ROOT/'supplemental.jsonl'
    done=list(map(json.loads,out.read_text().splitlines())) if out.exists() else []
    assert [r['pair_id'] for r in done]==[r['pair_id'] for r in pending[:len(done)]]
    prompt=(ROOT/'explanation-prompt.txt').read_text()
    assert digest(ROOT/'explanation-prompt.txt')==p['explanation_prompt_sha256']
    options={**p['options'],'max_tokens':2048}
    save(ROOT/'supplement-protocol.json',dict(options=options,selected=len(pending),policy='Selected every primary length stop, missing explanation or malformed first-line verdict. Independent replay of the exact same prompt and user input, with a larger output budget. The primary replay remains the basis for all original-to-replay comparisons.'))
    if len(done)==len(pending):return
    args=p['server_command']
    url='http://127.0.0.1:'+args[-1]
    with (ROOT/'supplement-server.log').open('a') as log:
        proc=subprocess.Popen(args,stdout=log,stderr=subprocess.STDOUT)
        try:
            for _ in range(120):
                if proc.poll() is not None:raise RuntimeError('Supplemental server stopped')
                try:
                    with urlopen(url+'/health',timeout=2) as r:
                        if json.load(r).get('status')=='ok':break
                except (URLError,TimeoutError):pass
                time.sleep(1)
            else:raise TimeoutError('Model startup')
            with out.open('a',buffering=1) as f:
                for i,row in enumerate(pending[len(done):],len(done)+1):
                    case=cases[row['pair_id']]
                    body=dict(model=p['model'],**options,messages=[dict(role='system',content=prompt),dict(role='user',content=case['input'])])
                    req=Request(url+'/v1/chat/completions',json.dumps(body).encode(),{'Content-Type':'application/json'})
                    start=time.perf_counter()
                    with urlopen(req,timeout=300) as resp:result=json.load(resp)
                    first,_,rest=result['choices'][0]['message']['content'].strip().partition('\n')
                    item=dict(pair_id=row['pair_id'],replay_verdict=first.strip() if first.strip() in ('T','F') else 'invalid',explanation=rest.strip(),seconds=time.perf_counter()-start,raw_response=result)
                    print(json.dumps(item,ensure_ascii=False),file=f,flush=True)
                    if i%20==0 or i==len(pending):print(i,'/',len(pending),flush=True)
        finally:
            proc.terminate()
            proc.wait(timeout=120)
if __name__=='__main__':main()
