// Independent explanation using shared labeled occurrences. Does not feed recovery.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {exactPairs} from '../../RQ3/relations/boundaries.mjs';
import {oracleIndex} from '../../scripts/simulation/validator.mjs';
const t=process.argv[2],read=f=>JSON.parse(fs.readFileSync(f));
const ds=['qualified','terser','javascript-obfuscator','js-confuser'];
const sourceEdges=(sg,common)=>new Set(sg.edges.filter(e=>common.has(e.from)&&common.has(e.to)).map(e=>JSON.stringify([e.from,e.to,e.kind])));
for(const {subject} of read(t+'/orig/jobs.json')){
 const conditions=ds.map(d=>{
  const dir=t+(d==='qualified'?'/orig/':'/')+d+'/'+subject;
  const [s,b,sg,bg]=['source','bundle','sourceGraph','bundleGraph'].map(k=>read(dir+'/run/'+k+'.json'));
  const labels=read(read(dir+'/job.json').truth).pairs;
  const m=exactPairs(labels,s,b,oracleIndex(s,b,labels));
  const reverse=new Map([...m].map(([s,b])=>[b,s]));
  const target=new Set(bg.edges.filter(e=>reverse.has(e.from)&&reverse.has(e.to)).map(e=>JSON.stringify([reverse.get(e.from),reverse.get(e.to),e.kind])));
  return {d,sg,m,target};
 });
 const common=conditions.reduce((acc,x)=>acc.intersection(new Set(x.m.keys())),new Set(conditions[0].m.keys()));
 const edges=sourceEdges(conditions[0].sg,common);
 for(const {d,sg,m,target} of conditions){
  const local=sourceEdges(sg,common);
  assert(local.size===edges.size&&local.isSubsetOf(edges));
  const counts={semantic:[0,0],structural:[0,0]};
  for(const k of edges){
   const [a,b,kind]=JSON.parse(k);
   const group=['sibling','contains'].includes(kind)?'structural':'semantic';
   counts[group][0]++;if(target.has(k))counts[group][1]++;
  }
  console.log([d,subject,common.size,...counts.semantic,...counts.structural].join(','));
 }
}
