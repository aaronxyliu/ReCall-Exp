// Re-score saved threshold-10 decisions with the RQ1 union-of-endpoints denominator.
// Run from ReCall Exp/manuscript. No inference or network access is needed.
import fs from 'node:fs';
import {execFileSync} from 'node:child_process';
import assert from 'node:assert/strict';
import {oracleIndex,requireAlignedInputs} from '../../scripts/simulation/validator.mjs';
const data='../../ReCall Dataset/qualified-dataset/';
const read=path=>JSON.parse(fs.readFileSync(path));
const {subjects}=read(data+'index.json');
assert.equal(subjects.length,35);
const sum={labels:0,correct:0,assessed:0,anchors:0,assessedAnchors:0};
for(const s of subjects){
  const folder='../results/rq1-min10-qwen38-local/subjects/'+s.subject+'/';
  const archive='../results/rq1-min1-qwen38-4090/'+s.subject+'/evidence.tar.gz';
  const inventory=name=>JSON.parse(execFileSync('tar',['-xOf',archive,'./run/'+name+'.json'],{maxBuffer:1024**3}));
  const idx=oracleIndex(inventory('source'),inventory('bundle'),read(data+s.records).pairs);
  requireAlignedInputs(idx);
  const known=new Set(idx.expected.values());
  const score=read(folder+'score.json');
  let correct=0, sources=0, anchors=0;
  for(const p of read(folder+'promotions.json')){
    assert(idx.sourceKeys.has(p.sourceId)&&idx.targetKeys.has(p.bundleId));
    const hit=idx.decision(p.sourceId,p.bundleId)==='accept';
    const source=known.has(idx.sourceKeys.get(p.sourceId));
    const assessed=source||idx.expected.has(idx.targetKeys.get(p.bundleId));
    sources+=source; correct+=hit; sum.assessed+=assessed;
    if(p.kind==='pog-anchor'){anchors+=hit; sum.assessedAnchors+=assessed;}
  }
  assert.deepEqual([idx.expected.size,correct,sources,anchors],[score.gt,score.overall_correct,score.overall_matched_source,score.pog_correct]);
  sum.labels+=idx.expected.size; sum.correct+=correct; sum.anchors+=anchors;
}
console.log(sum,{coverage:100*sum.anchors/sum.labels,anchorPrecision:100*sum.anchors/sum.assessedAnchors,recovery:100*sum.correct/sum.labels,precision:100*sum.correct/sum.assessed});
