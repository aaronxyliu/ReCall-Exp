// Controlled, anchor-only comparison on frozen RQ1 inventories. No model calls.
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import {identifyAnchors} from '../../../ReCall/components/pog/index.mjs';
import {readJSON,writeJSON} from '../../../ReCall/src/shared/artifacts.mjs';
import {oracleIndex,requireAlignedInputs} from '../simulation/validator.mjs';
globalThis.fetch=()=>{throw Error('Network disabled in anchor experiment')};
const [archive,subject,output]=process.argv.slice(2);
assert(output,'Usage: node pog-size-sensitivity.mjs ARCHIVE_ROOT SUBJECT OUTPUT');
const run=path.join(archive,'rq1-strict-one-to-one-real',subject,'run');
const read=n=>readJSON(path.join(run,n+'.json'));
const write=(name,value)=>writeJSON(path.join(output,name+'.json'),value);
const sha=p=>crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
const started=performance.now(),source=read('source'),bundle=read('bundle'),prior=read('anchors');
const key=p=>JSON.stringify([p.sourceId,p.bundleId]);
const sort=ps=>ps.map(key).sort();
assert.equal(prior.options.minFeatures,10);assert.equal(prior.options.featureMetric,'propertyOperations');
assert.equal(prior.options.libraryGate,false);assert.equal(prior.options.oneBundlePerSource,true);
assert.equal(prior.sourceDigest,source.inputDigest);assert.equal(prior.bundleDigest,bundle.inputDigest);
// Exact round-zero admission rules used by the frozen pipeline: libraryGate=false,
// oneBundlePerSource=true, preserve proposal order and skip claimed endpoints.
function admit(matches){const ss=new Set(),bs=new Set();return matches.filter(p=>{
 if(ss.has(p.sourceId)||bs.has(p.bundleId))return false;
 ss.add(p.sourceId);bs.add(p.bundleId);return true;
});}
const variants=[];
for(const threshold of [10,1]){
 const start=performance.now();
 const a=identifyAnchors(source,bundle,{...prior.options,minFeatures:threshold});
 const matchingSeconds=(performance.now()-start)/1000;
 if(threshold===10)assert.deepEqual(sort(a.matches),sort(prior.matches),'Default raw anchors changed');
 const accepted=admit(a.matches);
 if(threshold===10)assert.deepEqual(sort(accepted),sort(read('recovery').promotions.filter(p=>p.kind==='pog-anchor')),'Default admitted anchors changed');
 write('threshold-'+threshold+'-raw',a);
 write('threshold-'+threshold+'-initial',{promotions:accepted});
 variants.push({threshold,raw:a.matches,accepted,matchingSeconds});
}
// Oracle loading starts only after both matching outputs have been written.
const record=path.join(archive,'rq1-crosschunk-simulation-2026-11-10',subject,'ground-truth/relations.json');
const gt=readJSON(record);
const dataset=new URL('../../../ReCall Dataset/qualified-dataset/',import.meta.url);
const entry=readJSON(new URL('index.json',dataset)).subjects.find(e=>e.subject===subject);
const released=readJSON(new URL(entry.records,dataset));
const canonical=ps=>ps.map(p=>JSON.stringify([p.library,p.source,p.bundled])).sort();
assert.deepEqual(canonical(gt.pairs),canonical(released.pairs),'Archived labels disagree with released dataset');
const oracle=oracleIndex(source,bundle,gt.pairs);requireAlignedInputs(oracle);
const sm=new Map(source.functions.map(f=>[f.id,f])),bm=new Map(bundle.functions.map(f=>[f.id,f]));
const expectedLibraries=new Map([...oracle.expected].map(([b,s])=>[b,JSON.parse(s)[0]]));
function stats(pairs){
 const counts={total:pairs.length,correct:0,wrong:0,unassessed:0,crossLibrary:0};
 const targets=new Set(),assessedTargets=new Set(),libs={};
 for(const p of pairs){
  const d=oracle.decision(p.sourceId,p.bundleId),lib=sm.get(p.sourceId).library.name;
  const row=libs[lib]??={total:0,correct:0,wrong:0,unassessed:0};row.total++;
  const k=d==='accept'?'correct':d==='reject'?'wrong':'unassessed';counts[k]++;row[k]++;
  if(d==='accept')targets.add(oracle.targetKeys.get(p.bundleId));
  if(d!=='unassessed'){
   assessedTargets.add(oracle.targetKeys.get(p.bundleId));
   if(lib!==expectedLibraries.get(oracle.targetKeys.get(p.bundleId)))counts.crossLibrary++;
  }
 }
 const assessed=counts.correct+counts.wrong;
 return {...counts,assessed,precision:assessed?counts.correct/assessed:null,
  correctTargets:targets.size,recoveryRate:targets.size/oracle.expected.size,
  assessedTargets:assessedTargets.size,CLMR:assessed?counts.crossLibrary/assessed:null,byLibrary:libs};
}
const base=new Set(variants[0].accepted.map(key));
const rows=variants.map(v=>{
 const added=v.accepted.filter(p=>!base.has(key(p)));
 const current=new Set(v.accepted.map(key));
 const removed=variants[0].accepted.filter(p=>!current.has(key(p)));
 const labels=v.accepted.map(p=>({...p,outcome:oracle.decision(p.sourceId,p.bundleId),
  sourcePropertyOperations:sm.get(p.sourceId).propertyOperations,bundlePropertyOperations:bm.get(p.bundleId).propertyOperations}));
 write('threshold-'+v.threshold+'-scored-pairs',labels);
 return {threshold:v.threshold,matchingSeconds:v.matchingSeconds,raw:stats(v.raw),initial:stats(v.accepted),addedVs10:stats(added),removedVs10:stats(removed)};
});
const result={subject,denominator:oracle.expected.size,sourceFunctions:source.functions.length,bundleFunctions:bundle.functions.length,
 variants:rows,seconds:(performance.now()-started)/1000,alignment:'All released exact source and target endpoints present.',
 provenance:{sourceDigest:source.inputDigest,bundleDigest:bundle.inputDigest,sourceSHA256:sha(path.join(run,'source.json')),bundleSHA256:sha(path.join(run,'bundle.json')),archivedAnchorsSHA256:sha(path.join(run,'anchors.json')),oracleSHA256:sha(record),pogImplementationSHA256:sha(new URL('../../../ReCall/components/pog/index.mjs',import.meta.url)),runnerSHA256:sha(new URL(import.meta.url)),node:process.version},
 policy:'Frozen RQ1 inventories and stored own-body property-operation features; current identifyAnchors reproduced default raw proposal set and archived round-zero admitted anchors exactly before scoring. Threshold alone changes from >=10 to >=1. No graph exploration, AST matching, models or network. Oracle used after matching; predictions outside partial oracle unassessed.'};
write('comparison',result);console.log(JSON.stringify({subject,seconds:result.seconds,variants:rows.map(v=>({threshold:v.threshold,precision:v.initial.precision,correct:v.initial.correct,wrong:v.initial.wrong,total:v.initial.total}))}));
