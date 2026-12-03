import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {pipeline} from 'node:stream/promises';
import {Readable} from 'node:stream';
import {createGzip} from 'node:zlib';
import {astMatch, astMatchSignature} from '../../ReCall/src/analysis/ast-match.mjs';

const [corpus, subject, out] = process.argv.slice(2);
const roles = ['source', 'bundle'];
const elapsed = start => (performance.now() - start) / 1000;
const typedBuffer = array => Buffer.from(array.buffer, array.byteOffset, array.byteLength);
const signatures = new Map();
const textSignatures = new Map();
const sourceFrequency = [0];
const timing = {};
const codes = {};
const keys = {};

for (const role of roles) {
  const start = performance.now();
  const directory = path.join(corpus, 'subjects', subject);
  const ids = fs.readFileSync(path.join(directory, role + '.u32'));
  const offsets = fs.readFileSync(path.join(corpus, role + '.u64'));
  const fd = fs.openSync(path.join(corpus, role + '.utf8'), 'r');
  const entries = JSON.parse(fs.readFileSync(path.join(directory, role + '.json'), 'utf8'));
  assert.equal(ids.length, entries.count * 4);
  const roleKeys = new Uint32Array(entries.count);
  const seconds = new Float64Array(entries.count);
  const cached = new Map();
  const sample = [];
  try {
    for (let row = 0; row < roleKeys.length; row++) {
      const id = ids.readUInt32LE(row * 4);
      let key = cached.get(id);
      if (key === undefined) {
        const started = performance.now();
        const position = Number(offsets.readBigUInt64LE(id * 8));
        const length = Number(offsets.readBigUInt64LE((id + 1) * 8)) - position;
        const buffer = Buffer.allocUnsafe(length);
        assert.equal(fs.readSync(fd, buffer, 0, length, position), length);
        const code = buffer.toString('utf8');
        key = textSignatures.get(code);
        if (key === undefined) {
          const signature = astMatchSignature(code);
          key = 0;
          if (signature !== null) {
            key = signatures.get(signature);
            if (key === undefined) {
              key = signatures.size + 1;
              signatures.set(signature, key);
              sourceFrequency.push(0);
            }
          }
          textSignatures.set(code, key);
        }
        cached.set(id, key);
        seconds[row] = elapsed(started);
        if (sample.length < 24) sample.push({code, key});
      }
      roleKeys[row] = key;
      if (role === 'source' && key !== 0) sourceFrequency[key]++;
    }
  } finally {
    fs.closeSync(fd);
  }
  keys[role] = roleKeys;
  codes[role] = sample;
  fs.writeFileSync(path.join(out, role + '-normalization-seconds.f64'), typedBuffer(seconds));
  timing[role] = {
    seconds: elapsed(start), functions: roleKeys.length, distinctTexts: cached.size,
    unsupportedFunctions: roleKeys.reduce((count, key) => count + Number(key === 0), 0),
  };
  console.log(JSON.stringify({subject, role, ...timing[role]}));
}

for (const source of codes.source) {
  for (const bundle of codes.bundle) {
    assert.equal(astMatch(source.code, bundle.code), source.key !== 0 && source.key === bundle.key);
  }
}

const started = performance.now();
const offsets = new Uint32Array(keys.bundle.length + 1);
let count = 0;
for (let row = 0; row < keys.bundle.length; row++) {
  count += sourceFrequency[keys.bundle[row]];
  assert(count <= 0xffffffff, 'Too many accepted mappings for the pair format');
  offsets[row + 1] = count;
}
const sources = new Uint32Array(count);
const sourceKeys = keys.source;
const bundleKeys = keys.bundle;
for (let bundleRow = 0; bundleRow < bundleKeys.length; bundleRow++) {
  const key = bundleKeys[bundleRow];
  let next = offsets[bundleRow];
  // Check every source row, including rows without a usable signature.
  for (let sourceRow = 0; sourceRow < sourceKeys.length; sourceRow++) {
    if (sourceKeys[sourceRow] === key && key !== 0) sources[next++] = sourceRow;
  }
  assert.equal(next, offsets[bundleRow + 1]);
}
timing.comparisonSeconds = elapsed(started);
const writing = performance.now();
const writer = fs.createWriteStream(path.join(out, 'pairs.u32.gz'), {flags: 'wx'});
await pipeline(Readable.from([typedBuffer(offsets), typedBuffer(sources)]), createGzip({level: 1}), writer);
timing.outputSeconds = elapsed(writing);
timing.comparisons = sourceKeys.length * bundleKeys.length;
timing.acceptedPairs = count;
fs.writeFileSync(path.join(out, 'match.json'), JSON.stringify(timing, null, 2) + '\n', {flag: 'wx'});
