import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {recoverFunctions} from '../../../ReCall/components/pipeline/index.mjs';
import {oracleIndex, requireAlignedInputs, scoreSimulation} from '../simulation/validator.mjs';

const root = fileURLToPath(new URL('../../', import.meta.url));
const subject = process.argv[2];
const read = file => JSON.parse(fs.readFileSync(file));
const archive = path.join(root,'results/autodl-rq1-strict-2026-11-14/ReCall Exp/results');
const run = path.join(archive,'rq1-strict-one-to-one-real',subject,'run');
const get = name => read(path.join(run,name+'.json'));
const source = get('source'), bundle = get('bundle');
const sourceGraph = get('sourceGraph'), bundleGraph = get('bundleGraph');
const config = get('resolved-config').recovery;
const labels = read(path.join(archive,'rq1-crosschunk-simulation-2026-11-10',subject,'ground-truth/relations.json'));
const oracle = oracleIndex(source,bundle,labels.pairs);
requireAlignedInputs(oracle);
const revised = read(path.join(root,'results/autodl-rq1-prompt-recheck',subject,'run/recovery.json'));
const key = (s,b) => JSON.stringify([s,b]);
const judgments = new Map();
for (const trace of [get('recovery'), revised]) {
  for (const query of trace.queries) for (const check of query.checks) {
    if (check.validator === 'model') judgments.set(key(check.sourceId,query.bundleId),check.verdict);
  }
}
const vectors = new Map();
const model = 'qwen3-embedding:0.6b';
const digest = revised.modelDigests[model];
const api = 'http://127.0.0.1:11434/api/';
const tags = await fetch(api+'tags').then(r=>r.json());
assert.equal(tags.models.find(m=>m.name===model).digest,digest);
const cache = path.join(run,'model-cache/embed');
if(fs.existsSync(cache)) for (const file of fs.readdirSync(cache)) {
  const {request,response,modelDigests} = read(path.join(cache,file));
  assert.equal(modelDigests[model],digest);
  request.input.forEach((s,i)=>vectors.set(s,response.embeddings[i]));
}
const embed = async inputs => {
  const missing = [...new Set(inputs.filter(s=>!vectors.has(s)))];
  for(let i=0;i<missing.length;i+=12) {
    const input = missing.slice(i,i+12);
    const r = await fetch(api+'embed',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({model,input,truncate:true,keep_alive:'60m'})});
    if(!r.ok) throw Error(await r.text());
    const {embeddings} = await r.json();
    assert.equal(embeddings.length,input.length);
    input.forEach((s,j)=>vectors.set(s,embeddings[j]));
  }
  return inputs.map(s=>vectors.get(s));
};
const sourcePrecision = process.argv.includes('--source-precision');
const labeledSources = new Set(oracle.expected.values());
const baseline = sourcePrecision ? read(path.join(root,'results/pog-table4-simulation',subject+'.json')) : [];
const rows = [];
for (const threshold of (sourcePrecision ? [1,3] : [10,1,2,3])) {
  const calls = {recorded:0,oracle:0}, unique = new Set();
  const models = {embed,async validate({source,bundle}) {
    const k = key(source.id,bundle.id);
    unique.add(k);
    const known = judgments.has(k);
    calls[known?'recorded':'oracle']++;
    const verdict = known ? judgments.get(k) : oracle.decision(source.id,bundle.id)==='accept'?'accept':'reject';
    return {verdict,validator:'model'};
  }};
  const start = performance.now();
  const recovery = await recoverFunctions({source,bundle,sourceGraph,bundleGraph,config:{...config,minFeatures:threshold},models});
  const simulationSeconds = (performance.now()-start)/1000;
  assert.equal(recovery.status,'fixed-point');
  const stages = {};
  for (const p of recovery.promotions) {
    const d = stages[p.kind] ??= {total:0,accept:0,reject:0,unassessed:0};
    d.total++; d[oracle.decision(p.sourceId,p.bundleId)]++;
  }
  if (sourcePrecision) {
    assert.deepEqual(stages,baseline.find(r=>r.threshold===threshold).stages);
    const matched = recovery.promotions.filter(p=>labeledSources.has(oracle.sourceKeys.get(p.sourceId)));
    assert.equal(new Set(matched.map(p=>p.sourceId)).size,matched.length);
    const counts = {accept:0,reject:0,unassessed:0};
    for (const p of matched) counts[oracle.decision(p.sourceId,p.bundleId)]++;
    rows.push({subject,threshold,matchedSources:matched.length,...counts});
    continue;
  }
  const score = scoreSimulation(oracle,recovery);
  if(threshold===10) {
    const ids = ps=>ps.map(p=>JSON.stringify([p.sourceId,p.bundleId,p.kind])).sort();
    assert.deepEqual(ids(recovery.promotions),ids(revised.promotions));
  }
  rows.push({subject,threshold,stages,score,calls,distinctValidationPairs:unique.size,simulationSeconds});
}
const out = path.join(root,'results/pog-table4-simulation',sourcePrecision ? 'overall-source-precision' : '',subject+'.json');
fs.mkdirSync(path.dirname(out),{recursive:true});
fs.writeFileSync(out,JSON.stringify(rows,null,2)+'\n');
console.log(subject,'complete');
