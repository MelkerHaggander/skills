'use strict';
// H-08 and CSP constraints on the shipped assets, plus the exported API and label coverage.

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { app, registry } = require('./helpers');

const ROOT = path.join(__dirname, '..', '..');
const APP = fs.readFileSync(path.join(ROOT, 'study', 'assets', 'app.js'), 'utf8');
const CSS = fs.readFileSync(path.join(ROOT, 'study', 'assets', 'styles.css'), 'utf8');

// The raw source is scanned, comments and strings included, which is stricter than scanning code only.
const CODE = APP;
const DASHES = new RegExp('[' + String.fromCharCode(0x2013) + String.fromCharCode(0x2014) + ']');

test('app.js uses no HTML string sinks or dynamic code', () => {
  const forbidden = [/\binnerHTML\b/, /\bouterHTML\b/, /\binsertAdjacentHTML\b/, /\bdocument\s*\.\s*write(ln)?\b/, /\beval\s*\(/,
    /\bnew\s+Function\b/, /\bFunction\s*\(/, /\bsrcdoc\b/, /\bcreateContextualFragment\b/, /\bDOMParser\b/];
  for (const re of forbidden) {
    assert.equal(re.test(CODE), false, 'forbidden pattern ' + re);
    assert.equal(re.test(APP), false, 'forbidden pattern in comments or strings ' + re);
  }
});

test('timers are only called with functions', () => {
  const calls = [...CODE.matchAll(/\bset(?:Timeout|Interval)\s*\(\s*([^,)]*)/g)];
  assert.ok(calls.length >= 3);
  for (const m of calls) {
    const arg = m[1].trim();
    assert.ok(arg === 'function ()' || arg.startsWith('function') || /^[A-Za-z_$][\w$]*$/.test(arg), 'timer argument: ' + arg);
    assert.ok(!/^['"`]/.test(arg), 'string timer: ' + arg);
  }
});

test('app.js creates no script or style elements and sets no inline styles or handlers', () => {
  assert.equal(/createElement\s*\(\s*['"](script|style|iframe|link|object|embed)['"]/i.test(APP), false);
  assert.equal(/setAttribute\s*\(\s*['"](style|on[a-z]+|srcdoc|href)['"]/i.test(APP), false);
  assert.equal(/\.style\s*\.\s*cssText|\.setAttribute\(\s*'style'/.test(APP), false);
  assert.equal(/\bfetch\s*\(|XMLHttpRequest|WebSocket|EventSource|sendBeacon|importScripts|\bimport\s*\(\s*[A-Za-z_$'"`]/.test(CODE), false);
});

test('app.js and styles.css can be inlined safely', () => {
  assert.equal(/<\/script/i.test(APP), false);
  assert.equal(/<script/i.test(APP), false);
  assert.equal(APP.includes('<!--'), false);
  assert.equal(/<\/style/i.test(CSS), false);
  assert.equal(/@import/i.test(CSS), false);
  for (const m of CSS.matchAll(/url\(\s*(['"]?)([^'")]*)/gi)) assert.ok(m[2].startsWith('data:'), 'external url(): ' + m[2]);
  assert.match(APP, /^\/\*[\s\S]*?\*\/\s*\(function \(\) \{\s*'use strict';/);
});

test('no en dash or em dash in the shipped assets and tests', () => {
  const files = [path.join(ROOT, 'study', 'assets', 'app.js'), path.join(ROOT, 'study', 'assets', 'styles.css')];
  for (const f of fs.readdirSync(__dirname)) files.push(path.join(__dirname, f));
  for (const f of files) {
    const text = fs.readFileSync(f, 'utf8');
    assert.equal(DASHES.test(text), false, f);
  }
});

test('styles.css covers the required layout and accessibility rules', () => {
  for (const s of ['[hidden]', '.visually-hidden', ':focus-visible', '@media print', 'prefers-color-scheme: dark',
    'prefers-reduced-motion', 'min-width: 900px', 'max-width: 899.98px', 'minmax(0, 48rem)', 'html.print-solutions', '.is-locked [data-answer-bearing]',
    '[data-answer-bearing]', '.print-only', 'overflow-x: auto']) {
    assert.ok(CSS.includes(s), 'missing CSS rule: ' + s);
  }
  assert.match(CSS, /\[hidden\]\s*\{\s*display:\s*none\s*!important;\s*\}/);
});

test('the exported API has the documented modules', () => {
  assert.equal(typeof app.labels.format, 'function');
  assert.equal(typeof app.numeric.parseNumeric, 'function');
  assert.equal(typeof app.grading.gradeTask, 'function');
  assert.equal(typeof app.grading.summarizeAttempt, 'function');
  for (const k of ['emptyState', 'validateState', 'serialize']) assert.equal(typeof app.state[k], 'function', k);
  for (const k of ['start', 'update', 'submit', 'abandon', 'reconcile', 'retake']) assert.equal(typeof app.attempts[k], 'function', k);
  assert.equal(typeof app.report.buildReport, 'function');
  assert.equal(typeof app.report.fence, 'function');
  assert.equal(typeof app.storage.createStore, 'function');
  assert.equal(typeof app.ids.newRecordId, 'function');
});

test('every label key used by app.js exists in the registry', () => {
  const keys = new Set(Object.keys(registry.keys));
  const used = new Set();
  for (const m of APP.matchAll(/\bL\(\s*'([a-z0-9_]+)'(?!\s*\+)/g)) used.add(m[1]);
  for (const m of APP.matchAll(/\bL\([^;]*?\?\s*'([a-z0-9_]+)'\s*:\s*'([a-z0-9_]+)'/g)) {
    used.add(m[1]);
    used.add(m[2]);
  }
  const missing = [...used].filter((k) => !keys.has(k));
  assert.deepEqual(missing, []);
  assert.ok(used.size > 100, 'scan found ' + used.size + ' keys');
  for (const s of ['in_progress', 'submitted', 'expired', 'abandoned', 'draft', 'finished']) assert.ok(keys.has('status_' + s), s);
  for (const s of ['needs_work', 'meets_goal', 'extends_goal']) assert.ok(keys.has('level_' + s), s);
  for (const lang of Object.keys(registry.baseline)) {
    for (const k of used) assert.equal(typeof registry.baseline[lang][k], 'string', lang + ':' + k);
  }
});
