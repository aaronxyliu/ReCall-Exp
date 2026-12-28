import fs from 'node:fs';
import assert from 'node:assert/strict';
import {registerHooks} from 'node:module';
import {graphDigest,checkGraph} from '../../RQ1/runtime/components/graph/index.mjs';
import {oracleIndex,requireAlignedInputs} from '../../scripts/simulation/validator.mjs';

const base = process.argv[2], read = p=>JSON.parse(fs.readFileSync(p));
const job = read(base+'/job.json');
const [source,bundle,sg,bg,anchors,cfg]=['source','bundle','sourceGraph','bundleGraph','anchors','resolved-config'].map(n=>read(base+'/run/'+n+'.json'));
const config=cfg.recovery;
assert(config.minFeatures===1 && config.neighborhoodOrder==='source-first' && config.astBeforeRanking && config.oneBundlePerSource && config.radius===1 && !config.libraryGate);
checkGraph(sg,source); checkGraph(bg,bundle);
const blocked=()=>{throw Error('Offline: models and network prohibited')};
globalThis.fetch=blocked;
const engine=new URL('../../RQ1/runtime/components/pipeline/index.mjs',import.meta.url).href;
registerHooks({load(url,ctx,next){
  const r=next(url,ctx); if(url!==engine)return r;
  let code=Buffer.from(r.source).toString();
  function replaceOnce(a,b){assert.equal(code.split(a).length,2,a);code=code.replace(a,b)}
  // Same static branch as RQ3/sim-ablation. Candidate logging never supplies decisions.
  const mark='if(astAccepted){await reportVisit(libraryScope);continue;}';
  replaceOnce(mark,mark+'processed.add(state);continue;');
  replaceOnce('let astAccepted=false;', 'client.record(sourceId,entries);let astAccepted=false;');
  return {...r,source:code};
}});
const {recoverFunctions}=await import(engine);
const types=['sibling','contains','call','argument-reference','callee-callback','binding-reference'];
for(const graph of [sg,bg])for(const e of graph.edges)assert(types.includes(e.kind),e.kind);
const groups={sibling:['sibling'],contains:['contains'],call:['call'],other:types.slice(3)};
for(const k of types.slice(3)) groups[k]=[k];
const arms={all:types,pog:[]};
for(const [k,g] of Object.entries(groups)){
  arms['drop-'+k]=types.filter(t=>!g.includes(t));
  arms['only-'+k]=g;
}
arms.structural=types.slice(0,2);
arms.semantic=types.slice(2);
function prune(graph,keep){
  if(keep===types)return graph;
  const out={...graph,edges:graph.edges.filter(e=>keep.includes(e.kind))};
  out.graphDigest=graphDigest(out);return out;
}
const rows=[],sets={};
let idx,known;
function score(arm,promotions,pools){
  if(!idx){
    idx=oracleIndex(source,bundle,read(job.labels).pairs);
    requireAlignedInputs(idx);assert.equal(idx.expected.size,job.gt);
    known=new Set(idx.expected.values());
  }
  const correct=new Set(),reachable=new Set();
  let assessed=0,pog=0,ast=0,pogAssessed=0;
  assert.equal(new Set(promotions.map(p=>p.sourceId)).size,promotions.length);
  assert.equal(new Set(promotions.map(p=>p.bundleId)).size,promotions.length);
  for(const {sourceId:s,bundleId:b,kind} of promotions){
    assert(['pog-anchor','ast-recovered'].includes(kind));
    if(known.has(idx.sourceKeys.get(s))||idx.expected.has(idx.targetKeys.get(b))){
      assessed++;if(kind==='pog-anchor')pogAssessed++;
    }
    if(idx.decision(s,b)==='accept'){
      correct.add(b); reachable.add(b);
      if(kind==='pog-anchor')pog++; else ast++;
    }
  }
  assert.equal(pog,job.expected_pog);assert.equal(pog+ast,correct.size);
  for(const [s,ids] of pools)for(const b of ids)if(idx.decision(s,b)==='accept')reachable.add(b);
  sets[arm]=correct;
  const lost=sets.all.difference(correct).size, gained=correct.difference(sets.all).size;
  return {accepted:promotions.length,assessed,correct:correct.size,pog,pog_assessed:pogAssessed,ast,reachable:reachable.size,lost,gained};
}
for(const [arm,keep] of Object.entries(arms)){
  const start=performance.now();
  const a=prune(sg,keep),b=prune(bg,keep),pools=new Map();
  const models={embed:blocked,validate:blocked,record(s,entries){
    if(!pools.has(s))pools.set(s,new Set());
    const pool=pools.get(s); for(const [id] of entries)pool.add(id);
  }};
  const rec=await recoverFunctions({source,bundle,sourceGraph:a,bundleGraph:b,anchors,config,models});
  const ms=performance.now()-start;
  assert.equal(rec.status,'fixed-point');
  assert.equal(rec.stats.embeddingFunctions,0);
  assert.equal(rec.stats.validationCalls,rec.stats.astPreRankingAccepted);
  const counts=score(arm,rec.promotions,pools);
  rows.push({dataset:job.dataset,subject:job.subject,arm,gt:job.gt,...counts,
    rounds:rec.stats.rounds,ast_checks:rec.stats.astPreRankingChecks,source_edges:a.edges.length,bundle_edges:b.edges.length,
    llm_calls:0,embeddings:rec.stats.embeddingFunctions,loop_ms:ms});
}
const only=['sibling','contains','call','other'].map(k=>sets['only-'+k].difference(sets.pog));
const masks={};
for(const b of sets.all.difference(sets.pog)){
 const mask=only.reduce((m,set,i)=>m+(set.has(b)?2**i:0),0);
 masks[mask]=(masks[mask]||0)+1;
}
fs.writeFileSync(base+'/counts.json',JSON.stringify({rows,masks}));
