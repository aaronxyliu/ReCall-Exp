import {boundaries} from '../../RQ3/relations/boundaries.mjs';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {registerHooks} from 'node:module';
import {graphDigest} from '../../RQ1/runtime/components/graph/index.mjs';
import {oracleIndex,requireAlignedInputs} from '../../scripts/simulation/validator.mjs';
import {features} from '../../RQ3/sim-ablation/surrogate.mjs';
const [dir,tmp]=process.argv.slice(2);
const read=f=>JSON.parse(fs.readFileSync(f)), hash=s=>createHash('sha256').update(s).digest('hex');
const job=read(dir+'/job.json'),{dataset,subject}=job,root=dir+'/run/';
globalThis.fetch=()=>{throw Error('No network or inference permitted')};
const engine=new URL('../../RQ1/runtime/components/pipeline/index.mjs',import.meta.url).href;
registerHooks({load(url,ctx,next){
 const r=next(url,ctx);if(url!==engine)return r;
 let code=Buffer.from(r.source).toString();
 function patch(a,b){assert.equal(code.split(a).length,2,a);code=code.replace(a,b)}
 patch('cosine(vs[i],vs[i]);','if(vs[i]!==null)cosine(vs[i],vs[i]);');
 patch('const ranked=eligible.map',`client.rankings++;
  const missing=sv===null||bv.includes(null);
  if(missing&&eligible.length>1){client.skipped++;processed.add(state);continue;}
  const ranked=missing?[{id:eligible[0][0],score:0}]:eligible.map`);
 return {...r,source:code};
}});
const {recoverFunctions}=await import(engine);
const [source,bundle,sg,bg,anchors,baseline]=['source','bundle','sourceGraph','bundleGraph','anchors','recovery'].map(n=>read(root+n+'.json'));
const config=baseline.configuration;
assert(config.neighborhoodOrder==='source-first'&&config.minSimilarity===-1&&config.topK===3&&config.oneBundlePerSource&&config.astBeforeRanking&&config.minFeatures===1);
const shared=read(tmp+'/shared.json'), local=read(dir+'/cache.json');
const decisions=new Map(local.chat),vectors=new Map(),files=new Map();
for(const [h,f,i] of local.embeddings)shared.vectors[h]=[dataset+'/'+subject+'/run/model-cache/embed/'+f,i];
function get(s){
 if(vectors.has(s))return vectors.get(s);
 const id=hash(s),pair=shared.vectors[id];
 if(!pair)return null;
 const [name,i]=pair;
 if(!files.has(name))files.set(name,read(tmp+'/'+name));
 const record=files.get(name);
 assert.equal(record.request.input[i],s);
 const v=record.response.embeddings[i];vectors.set(s,v);return v;
}
const weights=read(tmp+'/'+dataset+'-weights.json')[subject],inferred=new Map();
function predict(h,m,b){
 if(!inferred.has(h)){
  const x=features(m,b);assert.equal(x.length,weights.length);
  inferred.set(h,x.reduce((sum,v,i)=>sum+v*weights[i],0)>0?'accept':'reject');
 }
 return inferred.get(h);
}

const sourceCut=boundaries(source,sg,read(root+'sourceModules.json'));
const bundleCut=boundaries(bundle,bg,read(root+'bundleModules.json'));
function cut(g,mask){
 const o={...g,edges:g.edges.filter(e=>!mask.removed.has(e))};
 assert.equal(g.edges.length-o.edges.length,mask.removed.size);
 o.graphDigest=graphDigest(o);return o;
}
const reducedS=cut(sg,sourceCut),reducedB=cut(bg,bundleCut);
const runs=[];
const seedIds=ps=>ps.filter(x=>x.kind==='pog-anchor').map(x=>[x.sourceId,x.bundleId]);
const seeds=seedIds(baseline.promotions);
for(const arm of ['full','cut']){
 const [sourceGraph,bundleGraph]=arm==='full'?[sg,bg]:[reducedS,reducedB];
 for(const policy of arm==='full'?['cache']:['cache','proxy']){
  const misses=new Set(),prompts=new Set(),extra=new Set(),missingVec=new Set(),predictedYes=new Set();
  const models={rankings:0,skipped:0,
   async embed(inputs){return inputs.map(s=>{const v=get(s);if(!v)missingVec.add(hash(s));return v})},
   async validate({source:s,bundle:b,minified:m}){
    const k=hash(JSON.stringify({source_function:s.code,minified_source_function:m,bundled_function:b.code}));
    prompts.add(k);let verdict=decisions.get(k);
    if(!verdict&&shared.verdicts[k]){verdict=shared.verdicts[k];extra.add(k)}
    if(!verdict){
     misses.add(k);verdict=policy==='cache'?'invalid':predict(k,m,b.code);
     if(verdict==='accept')predictedYes.add(k);
    }
    return {verdict,validator:'model'};
   }
  };
  const t=performance.now();
  const rec=await recoverFunctions({source,bundle,sourceGraph,bundleGraph,anchors,config,models});
  const ms=performance.now()-t;
  assert.equal(rec.status,'fixed-point');
  if(arm==='full'){
   const ids=p=>p.promotions.map(x=>[x.sourceId,x.bundleId,x.kind,x.round]);
   assert.equal(JSON.stringify(ids(rec))===JSON.stringify(ids(baseline)),true,'full sequence mismatch');
   assert.equal(models.skipped+misses.size+extra.size+missingVec.size,0);
   assert.equal(prompts.size,baseline.stats.model.validationRequests||0);
  }
  assert.deepEqual(seedIds(rec.promotions),seeds);
  runs.push({dataset,subject,arm,policy,source_edges:sourceGraph.edges.length,bundle_edges:bundleGraph.edges.length,prompts:prompts.size,other_cache:extra.size,uncached:misses.size,
    estimated_accepts:predictedYes.size,rankings:models.rankings,skipped_rankings:models.skipped,
    missing_vectors:missingVec.size,rounds:rec.stats.rounds,ms,promotions:rec.promotions.map(p=>[p.sourceId,p.bundleId,p.kind])});
 }
}
// No labels enter the recovery loop. Score only after all replays finish.
const truth=read(job.truth).pairs;const idx=oracleIndex(source,bundle,truth);requireAlignedInputs(idx);assert.equal(idx.expected.size,job.gt);
const known=new Set(idx.expected.values()),full=new Set();
const hits=new Map();
const rows=runs.map(({promotions,...r})=>{
 const matched=new Set();hits.set(r.policy+'/'+r.arm,matched);
 let correct=0,assessed=0,pog=0,ast=0,model=0,retained=0;
 for(const [s,b,kind] of promotions){
  if(known.has(idx.sourceKeys.get(s))||idx.expected.has(idx.targetKeys.get(b)))assessed++;
  if(idx.decision(s,b)!=='accept')continue;
  matched.add(b);
  if(r.arm==='full')full.add(b);
  if(full.has(b))retained++;
  correct++;
  if(kind==='pog-anchor')pog++;else if(kind==='ast-recovered')ast++;else if(kind==='model-recovered')model++;else throw Error(kind);
 }
 assert.equal(matched.size,correct);
 return {...r,gt:job.gt,predictions:promotions.length,assessed,correct,pog,ast,model,lost:full.size-retained,gained:correct-retained};
});

// Independent post-hoc checks. Every retained recovery must be reachable on both sides.
function connected(g,side){
 const adj=new Map(g.functions.map(f=>[f.id,[]]));
 for(const e of g.edges){adj.get(e.from).push(e.to);adj.get(e.to).push(e.from)}
 const seen=new Set(seeds.map(v=>v[side]));
 for(const v of seen)for(const w of adj.get(v))seen.add(w);
 return seen;
}
const sc=connected(reducedS,0),bc=connected(reducedB,1);
const sk=new Set([...sc].map(id=>idx.sourceKeys.get(id))),bk=new Set([...bc].map(id=>idx.targetKeys.get(id)));
const idMap=new Map(truth.map(p=>{
 const i=p.bundled.lastIndexOf('@');
 const key=JSON.stringify([p.bundled.slice(0,i),p.bundled.slice(i+1).split('-').map(Number)]);
 return [key,hash(JSON.stringify([p.library,p.source,p.originalBundled||p.bundled]))];
}));
assert.equal(idMap.size,job.gt);
const labels=ids=>[...ids].map(b=>{const k=idx.targetKeys.get(b);assert(idMap.has(k));return idMap.get(k)});
const pog=new Set(seeds.filter(([s,b])=>idx.decision(s,b)==='accept').map(([s,b])=>b));
const disconnected=new Set();
for(const b of full.difference(pog)){
 const k=idx.targetKeys.get(b);
 if(!bk.has(k)||!sk.has(idx.expected.get(k)))disconnected.add(b);
}
const sets={all:[...idMap.values()],pog:labels(pog),disconnected:labels(disconnected)};
for(const [name,set] of hits){
 assert(pog.isSubsetOf(set));
 if(name.endsWith('cut'))assert(set.isDisjointFrom(disconnected));
 sets[name]=labels(set.difference(pog));
}
const audit=m=>({counts:m.counts,factories:m.factory_count,unresolved:m.unresolved});
fs.writeFileSync(dir+'/scores.json',JSON.stringify({rows,disconnected:disconnected.size,source:audit(sourceCut),bundle:audit(bundleCut)}));
fs.writeFileSync(dir+'/hits.json',JSON.stringify(sets));
