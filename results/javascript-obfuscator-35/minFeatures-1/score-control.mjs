import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {enumerate} from '../../../../ReCall/src/analysis/measure.mjs';
const read=p=>JSON.parse(fs.readFileSync(p));
const subject=process.argv[2],dir='ReCall Dataset/javascript-obfuscator-dataset/'+subject;
const hist='ReCall Exp/results/rq1-crosschunk-simulation-2026-11-10/'+subject;
const src=read(hist+'/source.json');
const hashes=new Map(src.units.map(u=>[u.id,createHash('sha256').update(u.code).digest('hex')]));
const keys=new Map(src.functions.map(f=>[f.id,JSON.stringify([f.library?.name,hashes.get(f.unit)+'@'+(f.codeSpan??f.span).join('-')])]));
const pairs=read(dir+'/relations.json').pairs;
const out={};
for(const arm of ['obfuscated']){
 const row=read('ReCall Exp/results/javascript-obfuscator-35/'+subject+'/'+arm+'.json');
 const truth=new Map(pairs.map(p=>[arm==='original'?p.originalBundled:p.bundled,JSON.stringify([p.library,p.source.slice(p.source.lastIndexOf('#')+1)])]));
 const predictions=new Map(row.promotions.map(p=>[p.bundleId,p]));
 const counts=Object.fromEntries(['pog-anchor','ast-recovered','model-recovered'].map(k=>[k,[0,0,0]]));
 function score(id,span,unit){
  const p=predictions.get(id);if(!p)return;
  const c=counts[p.kind];const label=truth.get(unit+'@'+span.join('-'));c[0]++;
  if(label!==undefined){c[1]++;if(keys.get(p.sourceId)===label)c[2]++;}
 }
 if(arm==='original'){
  for(const f of read(hist+'/bundle.json').functions)score(f.id,f.codeSpan??f.span,f.unit);
 }else for(const a of read(dir+'/manifest.json').assets){
  const unit=a.url+'#'+a.sha256,scan=enumerate(fs.readFileSync(dir+'/'+a.output,'utf8'));
  for(const {node} of scan.functions){
   const parent=scan.parents.get(node),method=parent?.type==='MethodDefinition'||(parent?.type==='Property'&&(parent.method||['get','set'].includes(parent.kind)));
   score(unit+':'+node.range.join(':'),(method?parent:node).range,unit);
  }
 }
 assert.deepEqual([0,1,2].map(i=>Object.values(counts).reduce((s,c)=>s+c[i],0)),[row.promotions.length,row.score.assessedPredictions,row.score.correct]);
 out[arm]=counts;
}
console.log(JSON.stringify(out));
