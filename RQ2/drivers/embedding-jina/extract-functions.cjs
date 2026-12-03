'use strict';

// Freeze exact function texts and per-repository index arrays. Each role has
// its own text store because the checkpoint uses different inference prefixes.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');

const [staged, inventories, destination] = process.argv.slice(2).map(p => path.resolve(p));
const read = file => JSON.parse(fs.readFileSync(file, 'utf8'));
const subjects = read(path.join(staged, 'subject-list.json'));
const digest = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
fs.mkdirSync(destination);

for (const side of ['source', 'bundle']) {
  const hashes = new Map();
  const data = fs.openSync(path.join(destination, side + '.utf8'), 'wx');
  const offsets = [0];
  let total = 0;
  let bytes = 0;
  for (const subject of subjects) {
    const input = path.join(staged, 'subjects', subject, 'input');
    const inventory = path.join(inventories, 'subjects', subject, 'out', side + '.json');
    const inventoryBytes = fs.readFileSync(inventory);
    const functions = JSON.parse(inventoryBytes).functions;
    const byId = new Map(read(path.join(input, side + '.json')).files.map(entry => [entry.id, entry]));
    const files = new Map();
    const indices = Buffer.alloc(functions.length * 4);
    for (const [i, fn] of functions.entries()) {
      if (!files.has(fn.unit)) files.set(fn.unit, fs.readFileSync(path.join(input, byId.get(fn.unit).path), 'utf8'));
      const file = files.get(fn.unit);
      const [start, end] = fn.span;
      if (!Number.isSafeInteger(start) || !Number.isSafeInteger(end) || start < 0 || end <= start ||
          end > file.length) throw new Error(`Invalid UTF-16 span ${subject}: ${fn.id}`);
      const body = Buffer.from(file.slice(start, end));
      const key = digest(body);
      let index = hashes.get(key);
      if (index === undefined) {
        index = hashes.size;
        hashes.set(key, index);
        fs.writeSync(data, body);
        bytes += body.length;
        offsets.push(bytes);
      }
      indices.writeUInt32LE(index, i * 4);
    }
    const folder = path.join(destination, 'subjects', subject);
    fs.mkdirSync(folder, { recursive: true });
    fs.writeFileSync(path.join(folder, side + '.u32'), indices, { flag: 'wx' });
    fs.writeFileSync(path.join(folder, side + '.json'), JSON.stringify({
      count: functions.length, sha256: digest(inventoryBytes),
    }) + '\n', { flag: 'wx' });
    total += functions.length;
    console.log(subject, side, functions.length, hashes.size, Math.round(bytes / 1024 / 1024) + ' MiB unique');
  }
  fs.closeSync(data);
  const offsetBytes = Buffer.alloc(offsets.length * 8);
  for (const [i, offset] of offsets.entries()) offsetBytes.writeBigUInt64LE(BigInt(offset), i * 8);
  fs.writeFileSync(path.join(destination, side + '.u64'), offsetBytes, { flag: 'wx' });
  console.log({side, total, unique: hashes.size, bytes});
}
fs.copyFileSync(path.join(staged, 'subject-list.json'), path.join(destination, 'subject-list.json'));
