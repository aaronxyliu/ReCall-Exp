import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {oracleIndex, requireAlignedInputs} from '../simulation/validator.mjs';

const root = path.resolve(import.meta.dirname, '../..');
const read = file => JSON.parse(fs.readFileSync(file, 'utf8'));
const dataset = path.join(root, '../ReCall Dataset/qualified-dataset');
const subjects = read(path.join(dataset, 'index.json')).subjects;
const archive = path.join(root, 'results/autodl-rq1-strict-2026-11-14/ReCall Exp/results/rq1-strict-one-to-one-real');
const counts = () => ({tp: 0, wrongSingleton: 0, multiple: 0, unknownSingleton: 0, empty: 0});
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
      if (matches.length === 0) row.empty++;
      else if (matches.length > 1) row.multiple++;
      else {
        const verdict = oracle.decision(s.id, matches[0].id);
        if (verdict === 'accept') row.tp++;
        else if (verdict === 'reject') row.wrongSingleton++;
        else row.unknownSingleton++;
      }
    }
    for (const field of Object.keys(row)) totals[threshold-1][field] += row[field];
    rows.push({subject, threshold, ...row});
  }
}
assert.equal(subjects.length, 35);
assert.equal(targets, 58128);
const prior = read(path.join(root,'results/pog-table4-simulation/source-function-candidate-sets.json')).summary;
const summary = totals.map((row, i) => {
  const fp = row.wrongSingleton + row.multiple;
  assert.equal(row.empty, prior[i].empty);
  assert.equal(row.tp + fp + row.unknownSingleton, prior[i].assessedQueries + prior[i].unassessedOnly);
  return {threshold: i+1, ...row, fp, precision: row.tp/(row.tp+fp)};
});
const out = path.join(root, 'results/pog-table4-simulation/source-function-single-match-precision.json');
fs.writeFileSync(out, JSON.stringify({repositories: subjects.length, targets, summary, rows}, null, 2)+'\n');
console.table(summary);
