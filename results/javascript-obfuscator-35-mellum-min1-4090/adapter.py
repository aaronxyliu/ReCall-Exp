"""Loopback transport from ReCall's Ollama protocol to the two llama.cpp servers."""
import json
import time
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.request import Request, urlopen

CHAT = 'Mellum2.1-12B-A2.5B'
EMBED = 'qwen3-embedding:0.6b'
DIGESTS = {CHAT:'38bddfb1d61e8a57cb2b8c6a5abd0b5ea01f0402c664f06925cdacbe0e1d6183',
           EMBED:'06507c7b42688469c4e7298b0a1e16deff06caf291cf0a5b278c308249c3e439'}
def request(port, route, data):
    req = Request(f'http://127.0.0.1:{port}/{route}', json.dumps(data).encode(), {'Content-Type':'application/json'})
    with urlopen(req,timeout=280) as res:
        return json.load(res)

class Handler(BaseHTTPRequestHandler):
    def reply(self, data):
        body=json.dumps(data).encode()
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self,*args):
        pass
    def do_GET(self):
        if self.path=='/api/tags':
            self.reply({'models':[{'name':m,'digest':d} for m,d in DIGESTS.items()]})
        else:
            self.send_error(404)
    def do_POST(self):
        try:
            b=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            start=time.perf_counter_ns()
            if self.path=='/api/chat' and b['model']==CHAT:
                o=b['options']
                res=request(18421,'v1/chat/completions',dict(messages=b['messages'],temperature=o['temperature'],seed=o['seed'],max_tokens=o['num_predict'],chat_template_kwargs={'enable_thinking':False}))
                if res['usage']['prompt_tokens'] > o['num_ctx']:
                    print(json.dumps({'response_id':res['id'],'prompt_tokens':res['usage']['prompt_tokens'],'requested_context':o['num_ctx'],'server_capacity':32768}),flush=True)
                c=res['choices'][0]
                timing=res['timings']
                self.reply(dict(message=c['message'],done_reason=c['finish_reason'],response_id=res['id'],server_context_capacity=32768,requested_context=o['num_ctx'],prompt_eval_count=res['usage']['prompt_tokens'],eval_count=res['usage']['completion_tokens'],total_duration=time.perf_counter_ns()-start,prompt_eval_duration=round(timing['prompt_ms']*1e6),eval_duration=round(timing['predicted_ms']*1e6),timings=timing))
            elif self.path=='/api/embed' and b['model']==EMBED:
                res=request(18422,'v1/embeddings',dict(input=b['input'],encoding_format='float'))
                self.reply(dict(embeddings=[r['embedding'] for r in sorted(res['data'],key=lambda r:r['index'])],prompt_eval_count=res['usage']['prompt_tokens'],total_duration=time.perf_counter_ns()-start))
            else:
                self.send_error(404)
        except Exception as exc:
            traceback.print_exc()
            if hasattr(exc,'read'):print(exc.read()[:2000],flush=True)
            self.send_error(502)
HTTPServer(('127.0.0.1',18423),Handler).serve_forever()
