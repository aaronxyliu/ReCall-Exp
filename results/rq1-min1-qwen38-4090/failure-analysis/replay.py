"""Run a blind explanation replay of the Table 5 model errors on the 4090."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import time
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
WEIGHT = '1bce504dfecd84153666928a41d8a66706f0158d3a317bc5196b72819d7dc529'
DATA = '8aef0338b026d8bb5bb1b2fd72a08f8682a1be21a6c4dbc25f7d4ec85c0a1418'
PORT = 18424
MODEL = 'Qwen3.8-27B'
def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(4<<20), b''):
            h.update(chunk)
    return h.hexdigest()
def save(path, obj):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False)+'\n')
    tmp.replace(path)
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('dataset', type=Path)
    a = parser.parse_args()
    data = a.dataset/'evaluation.jsonl.gz'
    assert digest(data)==DATA
    base = (a.dataset/'validation/prompt.txt').read_text()
    assert hashlib.sha256(base.encode()).hexdigest()=='a2addb7f9d6b387872433ab22aaa4e47ec5552eb96e0ea737c61e4406774c34d'
    old = 'Output exactly one uppercase character: T for equivalent, or F for different. Output F only when there is clear evidence that they are not equivalent; otherwise output T. Do not output any other text.'
    new = ('Output T for equivalent, or F for different, on the first line. '
           'Output F only when there is clear evidence that they are not equivalent; otherwise output T. '
           'Then give a concise explanation. Identify the expressions and binding correspondence '
           'that support your verdict. If the result depends on a build flag, runtime condition, '
           'or external binding, state the dependency.')
    assert base.count(old)==1
    prompt = base.replace(old,new)
    (ROOT/'explanation-prompt.txt').write_text(prompt)
    cases = {}
    with gzip.open(data,'rt') as f:
        for row in map(json.loads,f):
            assert type(row['match']) is bool and row['rq1_verdict'] in ('accept','reject')
            if (row['rq1_verdict']=='accept')!=row['match']:
                kind='FN' if row['match'] else 'FP'
                assert row['pair_id'] not in cases
                cases[row['pair_id']]={**row,'error_type':kind}
    assert Counter(r['error_type'] for r in cases.values())=={'FP':436,'FN':96}
    with gzip.open(ROOT/'false-pairs.jsonl.gz','wt') as f:
        for case in cases.values():print(json.dumps(case,ensure_ascii=False),file=f)
    binary=Path('/root/autodl-tmp/funcpair/llama.cpp/build/bin/llama-server')
    weight=Path('/root/autodl-tmp/funcpair/qwen.gguf')
    assert digest(weight)==WEIGHT
    cmd=[str(binary),'-m',str(weight),'-ngl','all','-c','32768','-np','1','--reasoning','off','--cache-ram','0','--host','127.0.0.1','--port',str(PORT)]
    protocol=dict(dataset_sha256=DATA,model=MODEL,weight_sha256=WEIGHT,explanation_prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),server_command=cmd,
                  llama_cpp_commit=subprocess.check_output(['git','-C',str(binary.parents[2]),'rev-parse','HEAD'],text=True).strip(),
                  gpu=subprocess.check_output(['nvidia-smi','--query-gpu=name,driver_version','--format=csv,noheader'],text=True).strip(),
                  options=dict(temperature=0,seed=42,max_tokens=384,stream=False,chat_template_kwargs={'enable_thinking':False}),
                  selection='Every distinct assessed location pair incorrectly predicted by Qwen3.8-27B during the minFeatures=1 recovery run. Original input and Section 4.2.2 explanation prompt only; neither oracle label nor archived decision is sent.')
    manifest=ROOT/'protocol.json'
    if manifest.exists():assert json.loads(manifest.read_text())==protocol
    save(manifest,protocol)
    out=ROOT/'explanations.jsonl'
    done=[json.loads(line) for line in out.read_text().splitlines()] if out.exists() else []
    assert [r['pair_id'] for r in done]==list(cases)[:len(done)]
    if len(done)==len(cases):return
    with (ROOT/'server.log').open('a') as log:
        server=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT)
        try:
            for _ in range(120):
                if server.poll() is not None:raise RuntimeError('Model server exited during startup')
                try:
                    with urlopen(f'http://127.0.0.1:{PORT}/health',timeout=2) as r:
                        if json.load(r).get('status')=='ok':break
                except OSError:pass
                time.sleep(1)
            else:raise TimeoutError('Model startup')
            with out.open('a',buffering=1) as f:
                for i,case in enumerate(list(cases.values())[len(done):],len(done)+1):
                    body=dict(model=MODEL,**protocol['options'],messages=[dict(role='system',content=prompt),dict(role='user',content=case['input'])])
                    req=Request(f'http://127.0.0.1:{PORT}/v1/chat/completions',json.dumps(body).encode(),{'Content-Type':'application/json'})
                    start=time.perf_counter()
                    with urlopen(req,timeout=300) as r:result=json.load(r)
                    elapsed=time.perf_counter()-start
                    choice=result['choices'][0]
                    raw=choice['message']['content']
                    first,_,explanation=raw.strip().partition('\n')
                    verdict=first.strip() if first.strip() in ('T','F') else 'invalid'
                    item=dict(pair_id=case['pair_id'],subject=case['subject'],error_type=case['error_type'],match=case['match'],
                              original_verdict=case['rq1_verdict'],replay_verdict=verdict,explanation=explanation.strip(),seconds=elapsed,raw_response=result)
                    print(json.dumps(item,ensure_ascii=False),file=f,flush=True)
                    if i%20==0 or i==len(cases):print(i,'/',len(cases),flush=True)
        finally:
            server.terminate()
            server.wait(timeout=120)
if __name__=='__main__':main()
