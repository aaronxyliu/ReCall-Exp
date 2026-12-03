'use strict';

const fs = require('node:fs');
const path = require('node:path');
const {parse} = require('../standalone-v2/vendor/babel-parser');

const [staged, inventories, run] = process.argv.slice(2);
const read = file => JSON.parse(fs.readFileSync(file, 'utf8'));
const labels = read(path.join(run, 'labels.json'));
const subjects = read(path.join(staged, 'subject-list.json')).filter(s => s.startsWith('webpack/'));
const functionTypes = new Set([
  'FunctionDeclaration', 'FunctionExpression', 'ArrowFunctionExpression',
  'ObjectMethod', 'ClassMethod', 'ClassPrivateMethod',
]);
const metadata = new Set(['loc', 'extra', 'leadingComments', 'innerComments', 'trailingComments']);
const key = (pkg, file) => JSON.stringify([pkg, path.posix.normalize(file)]);
const labelsByFile = new Map();
for (const [id, [pkg, file, name]] of labels.entries()) {
  const location = key(pkg, file);
  if (!labelsByFile.has(location)) labelsByFile.set(location, []);
  labelsByFile.get(location).push([id, name]);
}

function parseFile(code) {
  const options = {
    sourceType: 'unambiguous',
    allowReturnOutsideFunction: true,
    allowUndeclaredExports: true,
    attachComment: false,
  };
  const grammars = [['jsx'], ['jsx', 'typescript'], ['typescript'], ['jsx', ['flow', {all: true}]]];
  let failure;
  for (const errorRecovery of [false, true]) {
    for (const plugins of grammars) {
      try {
        return parse(code, {...options, errorRecovery, plugins: ['decorators-legacy', ...plugins]}).program;
      } catch (error) {
        failure = error;
      }
    }
  }
  throw failure;
}

function nameOf(node, computed = false) {
  if (node?.type === 'Identifier' && !computed) return node.name;
  if (node?.type === 'StringLiteral' || node?.type === 'NumericLiteral') return String(node.value);
  return null;
}

function isModuleExports(node) {
  return node?.type === 'MemberExpression' && node.object?.type === 'Identifier'
    && node.object.name === 'module' && nameOf(node.property, node.computed) === 'exports';
}

function exportName(node) {
  if (isModuleExports(node)) return 'default';
  if (node?.type === 'MemberExpression' &&
      (isModuleExports(node.object) || (node.object?.type === 'Identifier' && node.object.name === 'exports'))) {
    return nameOf(node.property, node.computed);
  }
  return null;
}

function fileFunctions(ast, rows) {
  const names = new Map();
  const bindings = new Map();
  const add = (name, node) => {
    if (!name || !node) return;
    const row = rows.get(node.start + ':' + node.end);
    if (row === undefined) return;
    if (!names.has(name)) names.set(name, new Set());
    names.get(name).add(row);
  };
  const stack = [[ast, null]];
  while (stack.length) {
    const [node, parent] = stack.pop();
    if (functionTypes.has(node.type) && node.body) {
      add(nameOf(node.id), node);
      if (node.key) add(nameOf(node.key, node.computed), node);
      if (parent?.type === 'VariableDeclarator') add(nameOf(parent.id), node);
      if (parent?.type === 'ObjectProperty') add(nameOf(parent.key, parent.computed), node);
      if (parent?.type === 'ExportDefaultDeclaration') add('default', node);
      if (parent?.type === 'AssignmentExpression' && parent.right === node) {
        const left = parent.left;
        add(exportName(left) || nameOf(left) || nameOf(left.property, left.computed), node);
      }
    }
    for (const [field, value] of Object.entries(node)) {
      if (metadata.has(field) || !value || typeof value !== 'object') continue;
      if (Array.isArray(value)) {
        for (const child of value) if (child?.type) stack.push([child, node]);
      } else if (value.type) stack.push([value, node]);
    }
  }
  for (const statement of ast.body) {
    const declaration = statement.declaration ?? statement;
    if (declaration.type === 'FunctionDeclaration' && declaration.id) {
      bindings.set(declaration.id.name, declaration);
    }
    if (declaration.type === 'VariableDeclaration') {
      for (const variable of declaration.declarations) {
        if (variable.id.type === 'Identifier' && functionTypes.has(variable.init?.type)) {
          bindings.set(variable.id.name, variable.init);
        }
      }
    }
  }
  for (const statement of ast.body) {
    if (statement.type === 'ExportNamedDeclaration' && !statement.source) {
      for (const specifier of statement.specifiers) {
        if (specifier.type === 'ExportSpecifier') add(nameOf(specifier.exported), bindings.get(nameOf(specifier.local)));
      }
    }
    if (statement.type === 'ExportDefaultDeclaration' && statement.declaration?.type === 'Identifier') {
      add('default', bindings.get(statement.declaration.name));
    }
    const assignment = statement.expression;
    if (assignment?.type === 'AssignmentExpression' && assignment.operator === '=') {
      if (assignment.right.type === 'Identifier') add(exportName(assignment.left), bindings.get(assignment.right.name));
      if (isModuleExports(assignment.left) && assignment.right.type === 'ObjectExpression') {
        for (const item of assignment.right.properties) {
          if (item.type === 'ObjectProperty' && item.value.type === 'Identifier') {
            add(nameOf(item.key, item.computed), bindings.get(item.value.name));
          }
        }
      }
    }
  }
  return names;
}

for (const subject of subjects) {
  const started = performance.now();
  const input = path.join(staged, 'subjects', subject, 'input');
  const inventory = read(path.join(inventories, subject, 'source.json')).functions;
  const units = read(path.join(input, 'source.json')).files;
  const byUnit = new Map();
  for (const [index, fn] of inventory.entries()) {
    if (!byUnit.has(fn.unit)) byUnit.set(fn.unit, new Map());
    byUnit.get(fn.unit).set(fn.span.join(':'), index);
  }
  const endpoints = {};
  const parseFailures = [];
  const eligiblePackages = new Set(units.map(u => u.library.name));
  const supported = new Set(labels.filter(l => eligiblePackages.has(l[0])).map(l => l[0]));
  let parsed = 0;
  for (const unit of units) {
    const packagePath = path.posix.relative(unit.packageRoot, unit.path);
    const fileLabels = labelsByFile.get(key(unit.library.name, packagePath));
    if (!fileLabels?.length || !byUnit.has(unit.id)) continue;
    let ast;
    try {
      ast = parseFile(fs.readFileSync(path.join(input, unit.path), 'utf8'));
    } catch (error) {
      parseFailures.push({unit: unit.id, path: unit.path, error: error.message});
      continue;
    }
    parsed++;
    const names = fileFunctions(ast, byUnit.get(unit.id));
    for (const [id, name] of fileLabels) {
      const rows = names.get(name);
      if (!rows?.size) continue;
      endpoints[id] ??= [];
      endpoints[id].push(...rows);
    }
  }
  const output = path.join(run, 'subjects', subject);
  fs.mkdirSync(output, {recursive: true});
  const result = {subject, supportedPackages: [...supported].sort(), parsed, parseFailures,
                  labelsToRows: endpoints, seconds: (performance.now() - started) / 1000};
  const target = path.join(output, 'source-labels.json');
  fs.writeFileSync(target + '.tmp', JSON.stringify(result) + '\n');
  fs.renameSync(target + '.tmp', target);
  console.log(subject, supported.size, parsed, parseFailures.length, Object.keys(endpoints).length);
}
