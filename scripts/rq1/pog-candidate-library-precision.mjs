import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {oracleIndex, requireAlignedInputs} from '../simulation/validator.mjs';

const root = path.resolve(import.meta.dirname, '../..');
const read = file => JSON.parse(fs.readFileSync(file, 'utf8'));
const dataset = path.join(root, '../ReCall Dataset/qualified-dataset');
const subjects = read(path.join(dataset, 'index.json')).subjects;
const archive = path.join(root, 'results/autodl-rq1-strict-2026-11-14/ReCall Exp/results/rq1-strict-one-to-one-real');
const counts = () => ({correct: 0, wrong: 0, unassessed: 0, containsExact: 0});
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
    const buckets = Map.groupBy(source.functions.filter(eligible), f => f.pogHash);
    const row = counts();
    for (const b of bundle.functions.filter(eligible)) {
      const candidates = buckets.get(b.pogHash);
      if (!candidates) continue;
      const libraries = new Set(candidates.map(s => s.library.name));
      const expected = oracle.expected.get(oracle.targetKeys.get(b.id));
      if (expected === undefined) {
        row.unassessed += libraries.size;
        continue;
      }
      const [trueLibrary] = JSON.parse(expected);
      const correct = Number(libraries.has(trueLibrary));
      row.correct += correct;
      row.wrong += libraries.size - correct;
      if (candidates.some(s => oracle.sourceKeys.get(s.id) === expected)) {
        assert.equal(correct, 1);
        row.containsExact++;
      }
    }
    for (const field of Object.keys(row)) totals[threshold-1][field] += row[field];
    rows.push({subject, threshold, ...row});
  }
}
assert.equal(subjects.length, 35);
assert.equal(targets, 58128);
const summary = totals.map((row, i) => ({threshold: i+1, ...row,
  assessed: row.correct+row.wrong, precision: row.correct/(row.correct+row.wrong)}));
const out = path.join(root, 'results/pog-table4-simulation/candidate-library-precision.json');
fs.writeFileSync(out, JSON.stringify({repositories: subjects.length, targets, summary, rows}, null, 2)+'\n');
console.table(summary);
