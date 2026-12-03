import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {identifyAnchors} from '../../../ReCall/components/pog/index.mjs';
import {oracleIndex, requireAlignedInputs} from '../simulation/validator.mjs';

const root = path.resolve(import.meta.dirname, '../..');
const dataset = path.join(root, '../ReCall Dataset/qualified-dataset');
const archive = path.join(root, 'results/autodl-rq1-strict-2026-11-14/ReCall Exp/results/rq1-strict-one-to-one-real');
const results = path.join(root, 'results/pog-table4-simulation');
const read = file => JSON.parse(fs.readFileSync(file, 'utf8'));
const subjects = read(path.join(dataset, 'index.json')).subjects;
const summary = Array.from({length: 10}, (_, i) => ({minFeatures: i + 1, groundTruthSources: 0, correct: 0}));
const rows = [];

for (const {subject, records} of subjects) {
  const pairs = read(path.join(dataset, records)).pairs;
  const groundTruthSources = new Set(pairs.map(p => JSON.stringify([p.library, p.source]))).size;
  // Each released source occurrence has exactly one recorded bundled counterpart.
  assert.equal(groundTruthSources, pairs.length);
  const run = path.join(archive, subject, 'run');
  const source = read(path.join(run, 'source.json'));
  const bundle = read(path.join(run, 'bundle.json'));
  const options = read(path.join(run, 'anchors.json')).options;
  assert.equal(options.libraryGate, false);
  assert.equal(options.oneBundlePerSource, true);
  const oracle = oracleIndex(source, bundle, pairs);
  assert.equal(oracle.expected.size, pairs.length);
  requireAlignedInputs(oracle);
  const controls = read(path.join(results, subject + '.json'));
  for (const row of summary) {
    const {minFeatures} = row;
    const anchors = identifyAnchors(source, bundle, {...options, minFeatures});
    const sources = new Set(), targets = new Set(), correctTargets = new Set();
    for (const {sourceId, bundleId} of anchors.matches) {
      if (sources.has(sourceId) || targets.has(bundleId)) continue;
      sources.add(sourceId);
      targets.add(bundleId);
      if (oracle.decision(sourceId, bundleId) === 'accept') correctTargets.add(oracle.targetKeys.get(bundleId));
    }
    const correct = correctTargets.size;
    const control = controls.find(r => r.threshold === minFeatures);
    if (control) assert.equal(correct, control.stages['pog-anchor']?.accept ?? 0);
    rows.push({subject, minFeatures, groundTruthSources, correct});
    row.groundTruthSources += groundTruthSources;
    row.correct += correct;
  }
}
for (const row of summary) row.rate = row.correct / row.groundTruthSources;
fs.writeFileSync(path.join(results, 'ground-truth-source-recovery.json'),
  JSON.stringify({repositories: subjects.length, summary, rows}, null, 2) + '\n');
console.table(summary);
