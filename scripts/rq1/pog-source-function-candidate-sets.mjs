import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {oracleIndex, requireAlignedInputs} from '../simulation/validator.mjs';

const root = path.resolve(import.meta.dirname, '../..');
const read = file => JSON.parse(fs.readFileSync(file, 'utf8'));
const dataset = path.join(root, '../ReCall Dataset/qualified-dataset');
const subjects = read(path.join(dataset, 'index.json')).subjects;
const archive = path.join(root, 'results/autodl-rq1-strict-2026-11-14/ReCall Exp/results/rq1-strict-one-to-one-real');
const counts = () => ({correct: 0, wrong: 0, unassessed: 0, assessedQueries: 0, hitQueries: 0, queryPrecisionSum: 0, unassessedOnly: 0, empty: 0});
const thresholds = Array.from({length: 10}, (_, i) => i + 1);
const totals = thresholds.map(counts);
const rows = [];
let targets = 0;
for (const {subject, records} of subjects) {
  const run = path.join(archive, subject, 'run');
  const source = read(path.join(run, 'source.json'));
  const bundle = read(path.join(run, 'bundle.json'));
  const labels = read(path.join(dataset, records)).pairs;
  const oracle = oracleIndex(source, bundle, labels);
  requireAlignedInputs(oracle);
  targets += oracle.expected.size;
  for (const threshold of thresholds) {
    const eligible = f => f.pogHash && f.propertyOperations >= threshold;
    const buckets = Map.groupBy(bundle.functions.filter(eligible), f => f.pogHash);
    const row = counts();
    for (const s of source.functions.filter(eligible)) {
      const matches = buckets.get(s.pogHash) ?? [];
      let correct = 0, wrong = 0;
      for (const b of matches) {
        const verdict = oracle.decision(s.id, b.id);
        if (verdict === 'accept') correct++;
        else if (verdict === 'reject') wrong++;
      }
      row.correct += correct;
      row.wrong += wrong;
      row.unassessed += matches.length - correct - wrong;
      if (correct + wrong) {
        row.assessedQueries++;
        row.hitQueries += Number(correct > 0);
        row.queryPrecisionSum += correct / (correct + wrong);
      } else if (matches.length) row.unassessedOnly++;
      else row.empty++;
    }
    for (const field of Object.keys(row)) totals[threshold-1][field] += row[field];
    rows.push({subject, threshold, ...row});
  }
}
assert.equal(subjects.length, 35);
assert.equal(targets, 58128);
const summary = totals.map((row, i) => ({threshold: i+1, ...row,
  assessed: row.correct+row.wrong, precision: row.correct/(row.correct+row.wrong)}));
const prior = read(path.join(root,'results/pog-table4-simulation/all-candidate-precision.json')).summary;
for (const [i,r] of summary.entries()) {
  for (const field of ['correct','wrong','unassessed']) assert.equal(r[field],prior[i][field]);
  r.macroPrecision = r.queryPrecisionSum/r.assessedQueries;
  r.anyHitRate = r.hitQueries/r.assessedQueries;
}
const out = path.join(root, 'results/pog-table4-simulation/source-function-candidate-sets.json');
fs.writeFileSync(out, JSON.stringify({repositories: subjects.length, targets, summary, rows}, null, 2)+'\n');
console.table(summary.map(r=>[r.threshold,r.assessedQueries,r.hitQueries,...[r.precision,r.macroPrecision,r.anyHitRate].map(x=>(100*x).toFixed(2))]));
