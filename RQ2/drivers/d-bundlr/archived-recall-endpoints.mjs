import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const {createProject} = await import(pathToFileURL(path.resolve('ReCall/src/project.mjs')));
const {hash} = await import(pathToFileURL(path.resolve('ReCall/src/shared/artifacts.mjs')));
const [inputs, recoveredFile] = process.argv.slice(2);
const read = file => JSON.parse(fs.readFileSync(file, 'utf8'));
const mappings = read(recoveredFile).functions;
const lookups = {};
for (const role of ['source', 'bundle']) {
  const selected = new Map(mappings.map(row => [row[role].id, row[role]]));
  const files = new Set([...selected.keys()].map(id => id.replace(/:\d+:\d+$/, '')));
  const manifest = read(path.join(inputs, role + '.json'));
  manifest.files = manifest.files.filter(file => files.has(file.id));
  assert.equal(manifest.files.length, files.size);
  if (!selected.size) {
    lookups[role] = {};
    continue;
  }
  const project = createProject(manifest);
  const hashes = new Map(project.units.map(unit => [unit.id, hash(unit.code)]));
  const rows = project.functions.filter(fn => selected.has(fn.id));
  assert.equal(rows.length, selected.size);
  lookups[role] = Object.fromEntries(rows.map(fn => {
    const saved = selected.get(fn.id);
    assert.deepEqual(fn.span, saved.span);
    const span = fn.codeSpan || fn.span;
    if (role === 'bundle') {
      assert(fn.unit.endsWith('#' + hashes.get(fn.unit)));
      return [fn.id, fn.unit + '@' + span.join('-')];
    }
    assert.equal(fn.library.name, saved.library.name);
    return [fn.id, [fn.library.name, hashes.get(fn.unit) + '@' + span.join('-')]];
  }));
}
console.log(JSON.stringify(lookups));
