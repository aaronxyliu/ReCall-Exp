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
const other=['argument-reference','callee-callback','binding-reference'];
const arms={full:[],sibling:['sibling'],contains:['contains'],call:['call'],other,semantic:['call',...other]};
const runs=[];
for(const [arm,drop] of Object.entries(arms)){
 const prune=g=>{if(!drop.length)return g;const o={...g,edges:g.edges.filter(e=>!drop.includes(e.kind))};o.graphDigest=graphDigest(o);return o};
 const sourceGraph=prune(sg),bundleGraph=prune(bg);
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
  runs.push({dataset,subject,arm,policy,prompts:prompts.size,other_cache:extra.size,uncached:misses.size,
    estimated_accepts:predictedYes.size,rankings:models.rankings,skipped_rankings:models.skipped,
    missing_vectors:missingVec.size,rounds:rec.stats.rounds,ms,misses:[...misses],promotions:rec.promotions.map(p=>[p.sourceId,p.bundleId,p.kind])});
 }
}
// No labels enter the recovery loop. Score only after all replays finish.
const idx=oracleIndex(source,bundle,read(job.truth).pairs);requireAlignedInputs(idx);assert.equal(idx.expected.size,job.gt);
const known=new Set(idx.expected.values()),full=new Set();
const rows=runs.map(({promotions,...r})=>{
 let correct=0,assessed=0,pog=0,ast=0,model=0,retained=0;
 for(const [s,b,kind] of promotions){
  if(known.has(idx.sourceKeys.get(s))||idx.expected.has(idx.targetKeys.get(b)))assessed++;
  if(idx.decision(s,b)!=='accept')continue;
  if(r.arm==='full')full.add(b);
  if(full.has(b))retained++;
  correct++;
  if(kind==='pog-anchor')pog++;else if(kind==='ast-recovered')ast++;else if(kind==='model-recovered')model++;else throw Error(kind);
 }
 return {...r,gt:job.gt,predictions:promotions.length,assessed,correct,pog,ast,model,lost:full.size-retained,gained:correct-retained};
});
fs.writeFileSync(dir+'/scores.json',JSON.stringify(rows));
