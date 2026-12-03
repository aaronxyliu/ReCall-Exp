// Host-side staging. This script consumes sanitized inputs and emits no match data.
'use strict';

const fs = require('node:fs');
const path = require('node:path');
const { createHash } = require('node:crypto');
const ts = require('../ReCall/node_modules/typescript');

const root = __dirname;
const previous = path.join(root, 'standalone');
const output = path.join(root, 'standalone-v2');
const subjects = read(path.join(root, 'subject-list.json'));
const hash = bytes => createHash('sha256').update(bytes).digest('hex');
const manifestNames = ['source.json', 'bundle.json'];
const concreteDirective = /sourceMappingURL\s*=\s*data:[^\s"',`\\]+,[^\s"'`\\]+/i;

function read(file) {
  return JSON.parse(fs.readFileSync(file, 'utf8'));
}

function write(file, data) {
  fs.writeFileSync(file, JSON.stringify(data, null, 2) + '\n', { flag: 'wx' });
}

function fields(node) {
  return new Map(node.properties.filter(ts.isPropertyAssignment).map(p => [p.name.text, p.initializer]));
}

function staticStrings(node, allowNull = false) {
  return !!node && ts.isArrayLiteralExpression(node) &&
    node.elements.every(item => ts.isStringLiteralLike(item) ||
      (allowNull && item.kind === ts.SyntaxKind.NullKeyword));
}

function versionThree(node) {
  return node && ts.isNumericLiteral(node) && node.text === '3';
}

function offset(node) {
  if (!node || !ts.isObjectLiteralExpression(node)) return false;
  const props = fields(node);
  return ['line', 'column'].every(key => {
    const value = props.get(key);
    return value && ts.isNumericLiteral(value);
  });
}

function hasStaticPayload(props) {
  if (!versionThree(props.get('version'))) return false;
  const sources = props.get('sources');
  const content = props.get('sourcesContent');
  const mappings = props.get('mappings');
  if (staticStrings(sources) && mappings && ts.isStringLiteralLike(mappings)) {
    if (sources.elements.length && mappings.text.length) return true;
    if (staticStrings(content, true) && content.elements.some(item => item.text?.length)) return true;
  }
  const sections = props.get('sections');
  return sections && ts.isArrayLiteralExpression(sections) && sections.elements.some(section => {
    if (!ts.isObjectLiteralExpression(section)) return false;
    const entry = fields(section);
    const map = entry.get('map');
    return offset(entry.get('offset')) && ((map && ts.isObjectLiteralExpression(map) &&
      hasStaticPayload(fields(map))) || entry.get('url') && ts.isStringLiteralLike(entry.get('url')));
  });
}

function mapJSON(value) {
  if (value?.version !== 3) return false;
  return (Array.isArray(value.sources) && typeof value.mappings === 'string' &&
    ((value.sources.length > 0 && value.mappings.length > 0) ||
      value.sourcesContent?.some?.(x => typeof x === 'string' && x.length > 0))) ||
    (Array.isArray(value.sections) && value.sections.some(section =>
      section?.offset && (mapJSON(section.map) || typeof section.url === 'string')));
}

function scriptKind(file) {
  const name = file.split(/[?#]/)[0];
  if (name.endsWith('.tsx')) return ts.ScriptKind.TSX;
  if (/\.[cm]?ts$/i.test(name)) return ts.ScriptKind.TS;
  if (name.endsWith('.json')) return ts.ScriptKind.JSON;
  return ts.ScriptKind.JSX;
}

function sanitize(file, text) {
  // Avoid parsing files with no possible map keys. The exact check is on
  // object properties and literal values, not coincidental names in a file.
  const hint = /\bversion\b/.test(text) && /\b(?:mappings|sections)\b/.test(text);
  if (!hint && !/sourceMappingURL/i.test(text)) return { text, objects: 0, strings: 0, directives: 0 };
  const tree = ts.createSourceFile(file, text, ts.ScriptTarget.Latest, false, scriptKind(file));
  const changes = [];
  let objects = 0;
  let strings = 0;
  let directives = 0;
  const stack = [tree];
  while (stack.length) {
    const node = stack.pop();
    if (hint && ts.isObjectLiteralExpression(node) && hasStaticPayload(fields(node))) {
      changes.push([node.getStart(tree) + 1, node.end - 1]);
      objects++;
      continue;
    }
    if (ts.isStringLiteralLike(node)) {
      const start = node.getStart(tree);
      const match = concreteDirective.exec(node.text);
      let value;
      if (hint && node.text.trimStart().startsWith('{')) {
        try { value = JSON.parse(node.text); } catch { /* Ordinary JavaScript string. */ }
      }
      if (mapJSON(value)) {
        changes.push([start + 1, node.end - 1, '{}']);
        strings++;
      } else if (match) {
        const raw = concreteDirective.exec(text.slice(start, node.end));
        if (!raw) throw Error('Escaped inline map requires separate handling: ' + file);
        changes.push([start + raw.index, start + raw.index + raw[0].length]);
        directives++;
      }
    }
    if (ts.isTemplateExpression(node) && concreteDirective.test(node.getText(tree))) {
      throw Error('Inline map in template expression requires separate handling: ' + file);
    }
    ts.forEachChild(node, child => { stack.push(child); });
  }
  for (const match of text.matchAll(/(?:\/\/|\/\*)[\t ]*[@#][\t ]*sourceMappingURL[\t ]*=[\t ]*(\S+)/gi)) {
    const url = match[1];
    if (!/^data:/i.test(url) || !concreteDirective.test(match[0])) continue;
    if (!changes.some(([start, end]) => start <= match.index + match[0].indexOf('sourceMappingURL') &&
        end >= match.index + match[0].length)) {
      // Raw trailers were removed by the initial host preparation. Flag any
      // residual payload outside AST string/object ranges for review.
      throw Error('Residual inline map: ' + file);
    }
  }
  if (!changes.length) return { text, objects, strings, directives };
  let clean = text;
  for (const [start, end, prefix = ''] of changes.sort((a, b) => b[0] - a[0])) {
    const removed = text.slice(start, end);
    const masked = removed.replace(/[^\r\n\u2028\u2029]/g, ' ');
    if (prefix && !/^ {2}/.test(masked)) throw Error('Cannot preserve literal offsets: ' + file);
    clean = clean.slice(0, start) + prefix + masked.slice(prefix.length) + clean.slice(end);
  }
  if (clean.length !== text.length) throw Error('UTF-16 length changed: ' + file);
  return { text: clean, objects, strings, directives };
}

if (fs.existsSync(output)) throw Error('standalone-v2 already exists');
const draft = fs.mkdtempSync(path.join(root, '.standalone-v2-'));
try {
  const audit = [];
  for (const subject of subjects) {
    const input = path.join(previous, 'subjects', subject, 'input');
    const target = path.join(draft, 'subjects', subject, 'input');
    const receipt = read(path.join(root, 'evaluation', subject, 'receipt.json'));
    fs.mkdirSync(target, { recursive: true });
    const row = { subject, files: 0, objects: 0, strings: 0, directives: 0, changedFiles: [] };
    const seen = new Set();
    for (const name of manifestNames) {
      const manifest = read(path.join(input, name));
      if (manifest.subject !== subject) throw Error('Manifest subject mismatch: ' + subject);
      fs.copyFileSync(path.join(input, name), path.join(target, name));
      for (const entry of manifest.files) {
        const file = path.resolve(input, entry.path);
        if (!file.startsWith(input + path.sep) || /\.map(?:\.json)?(?:[?#]|$)/i.test(entry.path) ||
            fs.realpathSync(file) !== file) throw Error('Invalid manifest path: ' + entry.path);
        const raw = fs.readFileSync(file);
        const originalHash = hash(raw);
        if (originalHash !== receipt.files[entry.id]?.stagedSHA256) throw Error('Input hash changed: ' + file);
        row.files++;
        if (seen.has(file)) continue;
        seen.add(file);
        const masked = sanitize(file, raw.toString('utf8'));
        const dest = path.join(target, entry.path);
        fs.mkdirSync(path.dirname(dest), { recursive: true });
        if (!(masked.objects || masked.strings || masked.directives)) {
          fs.copyFileSync(file, dest, fs.constants.COPYFILE_FICLONE);
          continue;
        }
        const residual = sanitize(file, masked.text);
        if (residual.objects || residual.strings || residual.directives) throw Error('Residual map: ' + file);
        const clean = Buffer.from(masked.text, 'utf8');
        fs.writeFileSync(dest, clean, { flag: 'wx' });
        row.objects += masked.objects;
        row.strings += masked.strings;
        row.directives += masked.directives;
        row.changedFiles.push({ path: entry.path, previousSHA256: originalHash, sha256: hash(clean) });
      }
    }
    audit.push(row);
    console.log(subject, row.files, row.objects, row.strings, row.directives);
  }
  for (const name of ['STANDALONE-PROMPT.md', 'subject-list.json', 'run.sh', 'validate-spans.cjs']) {
    fs.copyFileSync(path.join(root, name), path.join(draft, name));
  }
  const babel = path.join(root, '../ReCall Dataset/provenance/collector/node_modules/@babel/parser');
  const vendor = path.join(draft, 'vendor', 'babel-parser');
  fs.mkdirSync(vendor, { recursive: true });
  for (const name of ['LICENSE', 'package.json']) fs.copyFileSync(path.join(babel, name), path.join(vendor, name));
  fs.mkdirSync(path.join(vendor, 'lib'));
  fs.copyFileSync(path.join(babel, 'lib/index.js'), path.join(vendor, 'lib/index.js'));
  const summary = audit.map(({ changedFiles, ...row }) => row);
  write(path.join(draft, 'preflight.json'), { subjects: summary });
  write(path.join(root, 'evaluation', 'standalone-v2-inputs.json'), { subjects: audit });
  fs.renameSync(draft, output);
} finally {
  fs.rmSync(draft, { recursive: true, force: true });
}
