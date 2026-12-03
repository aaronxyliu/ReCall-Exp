'use strict';

const fs = require('node:fs');
const path = require('node:path');
const { parse } = require('./vendor/babel-parser');

const root = __dirname;
const read = file => JSON.parse(fs.readFileSync(file, 'utf8'));
const functionTypes = new Set([
  'FunctionDeclaration', 'FunctionExpression', 'ArrowFunctionExpression',
  'ObjectMethod', 'ClassMethod', 'ClassPrivateMethod',
]);
const metadata = new Set(['loc', 'extra', 'leadingComments', 'innerComments', 'trailingComments']);

function spans(text, file) {
  let ast;
  const options = {
    sourceType: 'unambiguous',
    allowReturnOutsideFunction: true,
    allowUndeclaredExports: true,
    attachComment: false,
  };
  const grammars = [
    ['jsx'], ['jsx', 'typescript'], ['typescript'],
    ['jsx', ['flow', { all: true }]],
  ];
  let lastError;
  for (const errorRecovery of [false, true]) {
    for (const grammar of grammars) {
      try {
        ast = parse(text, { ...options, errorRecovery, plugins: ['decorators-legacy', ...grammar] });
        break;
      } catch (error) {
        lastError = error;
      }
    }
    if (ast) break;
  }
  if (!ast) throw Error(file + ': ' + lastError.message);
  const result = new Set();
  const stack = [ast.program];
  while (stack.length) {
    const node = stack.pop();
    if (functionTypes.has(node.type) && node.body) result.add(node.start + ':' + node.end);
    for (const [key, value] of Object.entries(node)) {
      if (metadata.has(key) || !value || typeof value !== 'object') continue;
      if (Array.isArray(value)) {
        for (const child of value) if (child?.type) stack.push(child);
      } else if (value.type) {
        stack.push(value);
      }
    }
  }
  return result;
}

function readUnits(input, subject, side) {
  const manifest = read(path.join(input, side + '.json'));
  if (manifest.subject !== subject) throw Error('Manifest subject mismatch');
  return new Map(manifest.files.map(file => [file.id, file]));
}

function unitSpans(input, units, id) {
  const unit = units.get(id);
  if (!unit) throw Error('Unknown manifest file ID: ' + id);
  const file = fs.realpathSync(path.resolve(input, unit.path));
  if (!file.startsWith(input + path.sep)) throw Error('File outside subject input: ' + unit.path);
  return spans(fs.readFileSync(file, 'utf8'), unit.path);
}

function validate(subject, input, out) {
  const status = read(path.join(out, 'status.json'));
  if (status.subject !== subject || !['completed', 'partial', 'blocked'].includes(status.status) ||
      !Array.isArray(status.skippedFiles)) throw Error('Invalid status.json');
  const functions = {};
  const counts = {};
  for (const side of ['source', 'bundle']) {
    const units = readUnits(input, subject, side);
    const records = read(path.join(out, side + '.json')).functions;
    if (!Array.isArray(records)) throw Error(side + '.json must contain a functions array');
    const byFile = new Map();
    const ids = new Set();
    for (const record of records) {
      if (typeof record.id !== 'string' || !record.id || ids.has(record.id) ||
          !Array.isArray(record.span) || record.span.length !== 2 ||
          !record.span.every(Number.isSafeInteger)) throw Error('Invalid or duplicate ' + side + ' record: ' + record.id);
      if (!byFile.has(record.unit)) byFile.set(record.unit, []);
      byFile.get(record.unit).push(record);
      ids.add(record.id);
    }
    for (const [id, group] of byFile) {
      const expected = unitSpans(input, units, id);
      for (const record of group) {
        const key = record.span.join(':');
        if (expected.delete(key)) continue;
        const end = ':' + record.span[1];
        const starts = [...expected].filter(s => s.endsWith(end)).map(s => Number(s.split(':')[0]));
        throw Error(side + ' ' + record.id + ' in ' + units.get(id).path +
          ': invalid or duplicate function span [' + record.span.join(', ') + ']' +
          (starts.length ? '. Parser starts with the same end: ' + starts.join(', ') : ''));
      }
    }
    functions[side] = ids;
    counts[side] = ids.size;
  }
  const pairs = read(path.join(out, 'recovery.json')).promotions;
  if (!Array.isArray(pairs)) throw Error('recovery.json must contain a promotions array');
  for (const pair of pairs) {
    for (const side of ['source', 'bundle']) {
      const id = pair[side + 'Id'];
      if (!functions[side].delete(id)) throw Error('Unknown or repeated ' + side + ' endpoint: ' + id);
    }
  }
  return { subject, ...counts, promotions: pairs.length };
}

function main() {
  const [subject, mode, side, unit] = process.argv.slice(2);
  if (!read(path.join(root, 'subject-list.json')).includes(subject)) {
    throw Error('Usage: node validate-spans.cjs SUBJECT [--list source|bundle FILE_ID]');
  }
  const dir = path.join(root, 'subjects', subject);
  const input = fs.realpathSync(path.join(dir, 'input'));
  if (mode === '--list' && ['source', 'bundle'].includes(side) && unit) {
    console.log(JSON.stringify([...unitSpans(input, readUnits(input, subject, side), unit)]
      .map(key => key.split(':').map(Number))));
  } else if (mode === undefined) {
    console.log(JSON.stringify(validate(subject, input, path.join(dir, 'out'))));
  } else {
    throw Error('Usage: node validate-spans.cjs SUBJECT [--list source|bundle FILE_ID]');
  }
}

if (require.main === module) {
  try {
    main();
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
}

module.exports = { spans };
