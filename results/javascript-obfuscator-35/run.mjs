import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {extractFeatures,identifyAnchors} from '../../../ReCall/components/pog/index.mjs';
import {resolveModules} from '../../../ReCall/components/modules/index.mjs';
import {buildGraph} from '../../../ReCall/components/graph/index.mjs';
import {recoverFunctions} from '../../../ReCall/components/pipeline/index.mjs';
import {implementationDigest} from '../../../ReCall/src/workflow/run.mjs';
import {normalizeConfig} from '../../../ReCall/src/config.mjs';
import {oracleIndex,requireAlignedInputs,simulationClient,scoreSimulation} from '../../scripts/simulation/validator.mjs';
const subject=process.argv[2], arm=process.argv[3];
assert(['original','obfuscated'].includes(arm));
const root=import.meta.dirname;
const threshold=process.argv[4]===undefined ? 10 : Number(process.argv[4]);
assert(Number.isSafeInteger(threshold) && threshold>=1);
const outputRoot=threshold===10 ? root : path.join(root,'minFeatures-'+threshold);
const dir=path.join(outputRoot,subject);
const corpus=path.resolve(root,'../../../ReCall Dataset/javascript-obfuscator-dataset',subject);
const old=path.resolve(root,'../rq1-crosschunk-simulation-2026-11-10',subject);
const read=p=>JSON.parse(fs.readFileSync(p));
const transformed=read(path.join(corpus,'manifest.json'));
const truth=read(path.join(corpus,'relations.json'));
const paired=truth.pairs.map(p=>({...p,bundled:arm==='original'?p.originalBundled:p.bundled}));
const config=normalizeConfig({recovery:{minFeatures:threshold}});
const source=read(path.join(old,'source.json'));
const sourceGraph=read(path.join(old,'isolated/sourceGraph.json'));
let bundle,bundleGraph;
if (arm==='original') {
  bundle=read(path.join(old,'bundle.json'));
  bundleGraph=read(path.join(old,'bundleGraph.json'));
} else {
  const manifest=read(path.join(old,'input/bundle.json'));
  const assets=new Map(transformed.assets.map(a=>[a.url+'#'+a.originalSHA256,a]));
  assert.equal(manifest.files.length,assets.size);
  // Materialize only the transformed bytes in the original relative chunk layout.
  assert.equal(manifest.roots.length,1);
  const originalRoot=manifest.roots[0];
  const layout=path.resolve(root,'../../../ReCall Dataset/.work/obfuscated-layout',subject);
  const relocate=file=>{
    const relative=path.relative(originalRoot,file);
    assert(!relative.startsWith('..') && !path.isAbsolute(relative));
    return path.join(layout,relative);
  };
  manifest.roots=[layout];
  manifest.files=manifest.files.map(f=>{
    const a=assets.get(f.id);
    const target=relocate(f.path), output=path.join(corpus,a.output);
    fs.mkdirSync(path.dirname(target),{recursive:true});
    if (!fs.existsSync(target)) fs.linkSync(output,target);
    assert.equal(createHash('sha256').update(fs.readFileSync(target)).digest('hex'),a.sha256);
    return {...f,path:target,id:a.url+'#'+a.sha256,...(f.aliasPaths?{aliasPaths:f.aliasPaths.map(relocate)}:{})};
  });
  bundle=extractFeatures(manifest);
  const moduleMap=resolveModules(bundle,{...config.modules,isolateLibraries:false});
  bundleGraph=buildGraph(bundle,{...config.graph,moduleMap,isolateLibraries:false});
}
const oracle=oracleIndex(source,bundle,paired);
requireAlignedInputs(oracle);
assert.equal(oracle.expected.size,paired.length);
const anchors=identifyAnchors(source,bundle,config.recovery);
const models=simulationClient(config.models,oracle);
const digest=await models.metadata();
assert.equal(digest[config.models.embeddingModel],'ac6da0dfba84a81fdbfbaf330198c33cd77c4cdfc53e8bc50eb581914a15621d');
const embed=models.embed;
const vectors=new Map();
const cacheDir=path.resolve(root,'../../../ReCall Dataset/.work/obfuscation-embeddings',digest[config.models.embeddingModel]);
fs.mkdirSync(cacheDir,{recursive:true});
const cachedFile=x=>path.join(cacheDir,createHash('sha256').update(x).digest('hex')+'.json');
models.embed=async inputs=>{
  for (const x of inputs) if (!vectors.has(x) && fs.existsSync(cachedFile(x))) {
    vectors.set(x,read(cachedFile(x)));
  }
  const missing=[...new Set(inputs.filter(x=>!vectors.has(x)))];
  if(missing.length){
    const values=await embed(missing);
    missing.forEach((x,i)=>{
      vectors.set(x,values[i]);
      const file=cachedFile(x);
      fs.writeFileSync(file+'.'+process.pid,JSON.stringify(values[i]));
      fs.renameSync(file+'.'+process.pid,file);
    });
  }
  return inputs.map(x=>vectors.get(x));
};
const result=await recoverFunctions({source,bundle,sourceGraph,bundleGraph,anchors,models,config:config.recovery});
assert.equal(result.status,'fixed-point');
assert.equal(models.stats.validationRequests,0);
const score=scoreSimulation(oracle,result);
const stages={};
for (const kind of ['pog-anchor','ast-recovered','model-recovered']) {
  const promotions=result.promotions.filter(p=>p.kind===kind);
  const stage=scoreSimulation(oracle,{promotions});
  stages[kind]={accepted:promotions.length,assessed:stage.assessedPredictions,correct:stage.correct};
}
assert.equal(Object.values(stages).reduce((n,s)=>n+s.correct,0),score.correct);
const row={subject,arm,score,stages,basePairs:truth.originalPairs,implementation:implementationDigest(),embeddingDigest:digest,config:config.recovery,sourceFunctions:source.functions.length,bundleFunctions:bundle.functions.length,parseErrors:bundle.diagnostics.filter(d=>d.kind==='parse-error'),anchors:anchors.matches.length,oracleCalls:models.oracleStats,rounds:result.stats.rounds,promotions:result.promotions.map(({sourceId,bundleId,kind,validator})=>({sourceId,bundleId,kind,validator}))};
fs.mkdirSync(dir,{recursive:true});
fs.writeFileSync(path.join(dir,arm+'.'+process.pid+'.tmp'),JSON.stringify(row));
fs.renameSync(path.join(dir,arm+'.'+process.pid+'.tmp'),path.join(dir,arm+'.json'));
console.log(subject,arm,JSON.stringify(score));
