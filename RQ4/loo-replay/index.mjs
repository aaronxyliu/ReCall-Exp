import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {features} from '../../RQ3/sim-ablation/surrogate.mjs';
const base=process.argv[2],decode=f=>JSON.parse(fs.readFileSync(f)),key=s=>createHash('sha256').update(s).digest('hex');
const system=fs.readFileSync('RQ4/qwen-original-4090/original-prompt.txt','utf8');
const embeddings=[],chat=[],rows=[];
for(const api of ['embed','chat']){
 const dir=base+'/run/model-cache/'+api;
 if(!fs.existsSync(dir))continue;
 for(const f of fs.readdirSync(dir).sort()){
  if(!f.endsWith('.json'))continue;
  const {request:r,response:v,modelDigests:g}=decode(dir+'/'+f);
  assert.equal(g['qwen3-embedding:0.6b'],'06507c7b42688469c4e7298b0a1e16deff06caf291cf0a5b278c308249c3e439');
  if(api==='embed'){
   assert.equal(r.model,'qwen3-embedding:0.6b');
   r.input.forEach((s,i)=>{assert.equal(v.embeddings[i].length,1024);embeddings.push([key(s),f,i]);});
   continue;
  }
  assert.equal(g['qwen3.8-27b'],'1bce504dfecd84153666928a41d8a66706f0158d3a317bc5196b72819d7dc529');
  assert.equal(r.model,'qwen3.8-27b');assert.equal(r.messages[0].content,system);
  assert.equal(r.think,false);assert.deepEqual(r.options,{temperature:0,num_ctx:32768,num_predict:384,seed:42});
  const s=r.messages.at(-1).content, h=key(s), a=v.message.content.trim();
  chat.push([h,({T:'accept',F:'reject'})[a]??'invalid']);
  if(a==='T'||a==='F'){
   const {minified_source_function:x,bundled_function:y}=JSON.parse(s);
   rows.push([h,+(a==='T'),...features(x,y)]);
  }
 }
}
fs.writeFileSync(base+'/cache.json',JSON.stringify({embeddings,chat,rows}));
