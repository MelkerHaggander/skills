'use strict';
// Shared helpers for the browser tests. Each guide is built from its course JSON and opened from a file://
// address in a fresh Chromium profile. Any other request is blocked and fails the test, and so does any
// JavaScript error.

const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { after } = require('node:test');
const { chromium } = require('playwright');

const ROOT = path.resolve(__dirname, '..', '..');
const FIXTURES = path.join(ROOT, 'tests', 'fixtures');
const COURSES = {
  'exam-en': path.join(FIXTURES, 'exam-en.json'),
  'project-en': path.join(FIXTURES, 'project-en.json'),
  'slice-sv': path.join(FIXTURES, 'slice-sv.json'),
  example: path.join(ROOT, 'study', 'assets', 'example-course.json')
};

const OUT = fs.mkdtempSync(path.join(os.tmpdir(), 'study-browser-'));
let browser = null;
after(async () => {
  if (browser) await browser.close();
  fs.rmSync(OUT, { recursive: true, force: true });
});

// Formats a label of the course the way the app does.
function labeler(course) {
  return (key, values) => {
    assert.ok(Object.hasOwn(course.ui_labels, key), 'unknown label ' + key);
    return course.ui_labels[key].replace(/\{(\w+)\}/g, (m, name) => (values && name in values ? String(values[name]) : m));
  };
}

const built = new Map();

// Builds a course and returns { course, file, L }. `change` may alter the course before the build;
// `key` then names the variant.
function guide(name, change, key) {
  const id = change ? key : name;
  if (!built.has(id)) {
    const course = JSON.parse(fs.readFileSync(COURSES[name], 'utf8'));
    if (change) change(course);
    built.set(id, buildCourse(course, id));
  }
  return built.get(id);
}

function buildCourse(course, id) {
  const source = path.join(OUT, id + '.json');
  const file = path.join(OUT, id + '.html');
  fs.writeFileSync(source, JSON.stringify(course));
  execFileSync('python3', [path.join(ROOT, 'study', 'scripts', 'build_study.py'), '--input', source, '--output', file,
    '--assets-dir', path.join(FIXTURES, 'assets')], { stdio: 'pipe' });
  return { course, file, L: labeler(course) };
}

// Opens a guide and returns its page. Options: viewport, dark, noScript, clock (a paused fake clock that
// starts at this time), init (a function that runs before the page's own code), context (reuse a profile).
async function open(t, g, options = {}) {
  browser = browser || await chromium.launch();
  const context = options.context || await browser.newContext({
    viewport: options.viewport || { width: 1280, height: 900 },
    colorScheme: options.dark ? 'dark' : 'light',
    javaScriptEnabled: !options.noScript
  });
  const problems = [];
  if (!options.context) {
    await context.route('**/*', (route) => {
      const url = route.request().url();
      if (/^(file|data|blob):/.test(url)) return route.continue();
      problems.push('external request: ' + url);
      return route.abort();
    });
  }
  const page = await context.newPage();
  page.on('pageerror', (e) => problems.push('page error: ' + e.message));
  page.on('console', (m) => m.type() === 'error' && problems.push('console error: ' + m.text()));
  if (options.init) await page.addInitScript(options.init);
  if (options.clock) await page.clock.install({ time: options.clock });
  await page.goto('file://' + g.file);
  if (options.clock) await page.clock.pauseAt(options.clock + 1000);
  t.after(async () => {
    const appError = options.noScript ? null : await page.locator('[id="_s.apperror"]:not([hidden])').textContent({ timeout: 200 }).catch(() => null);
    if (!options.context) await context.close();
    assert.deepEqual(problems, [], 'the guide works without errors and external requests');
    assert.equal(appError, null, 'the guide shows no error message');
  });
  return page;
}

const task = (page, id) => page.locator(`article.task[data-task-id="${id}"]`);
const exam = (page, id) => page.locator(`section.assessment[data-assessment-id="${id}"]`);
const button = (scope, label) => scope.getByRole('button', { name: label, exact: true });
const result = (page, id) => task(page, id).locator('.result').getAttribute('data-result');

// Fills in an answer by task kind: an option ID or a list of them, or text.
async function answer(page, id, value) {
  const box = task(page, id);
  const kind = await box.getAttribute('data-task-kind');
  if (kind === 'single_choice') return box.locator(`input[value="${value}"]`).check();
  if (kind === 'multiple_choice') {
    for (const v of value) await box.locator(`input[value="${v}"]`).check();
    return undefined;
  }
  return box.locator(kind === 'numeric' ? 'input.numeric-input' : 'textarea').first().fill(value);
}

// The saved progress in the browser's storage, or null.
function stored(page) {
  return page.evaluate(() => {
    const key = Object.keys(localStorage).find((k) => k.startsWith('study:1:'));
    return key ? JSON.parse(localStorage.getItem(key)) : null;
  });
}

// Waits until the saved progress satisfies `check` and returns it. The app saves typed text after a short pause.
async function waitStored(page, check) {
  for (let i = 0; i < 100; i++) {
    const state = await stored(page);
    if (state && check(state)) return state;
    await new Promise((resolve) => setTimeout(resolve, 50));
  }
  throw new Error('the expected progress was never saved');
}

async function download(page, click) {
  const [file] = await Promise.all([page.waitForEvent('download'), click()]);
  return { name: file.suggestedFilename(), text: fs.readFileSync(await file.path(), 'utf8') };
}

module.exports = { ROOT, FIXTURES, COURSES, OUT, guide, buildCourse, open, task, exam, button, result, answer, stored, waitStored, download };
