'use strict';
// What an assessment shows on screen and in print, plus the print and table CSS rules.

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { app, makeContext, idGen, T0 } = require('./helpers');

const A = app.attempts;
const S = app.state;
const CSS = fs.readFileSync(path.join(__dirname, '..', '..', 'study', 'assets', 'styles.css'), 'utf8');

function env() {
  const cx = makeContext();
  return { cx, state: S.emptyState(cx, T0), ids: idGen() };
}

function flags(v) {
  return { concealed: v.concealed, locked: v.locked, printNote: v.printNote, showResults: v.showResults };
}

// Body of the first "@media <query> {" block, by brace matching.
function mediaBlock(query) {
  const start = CSS.indexOf('@media ' + query + ' {');
  assert.ok(start >= 0, 'missing @media ' + query);
  let depth = 0;
  for (let i = CSS.indexOf('{', start); i < CSS.length; i++) {
    if (CSS[i] === '{') depth++;
    else if (CSS[i] === '}' && --depth === 0) return CSS.slice(start, i + 1);
  }
  throw new Error('unbalanced braces');
}

test('without any attempt the questions are concealed on screen; nothing is locked or noted', () => {
  const e = env();
  const v = A.assessmentView(e.state, 'x1', null);
  assert.deepEqual(flags(v), { concealed: true, locked: false, printNote: false, showResults: true });
  assert.equal(v.attempt, null);
  assert.equal(v.review, null);
});

test('a timed attempt locks only its own assessment and asks for the print note', () => {
  const e = env();
  const att = A.start(e.state, e.cx, 'x2', 'timed', 20, T0, e.ids).attempt;
  const v = A.assessmentView(e.state, 'x2', null);
  assert.deepEqual(flags(v), { concealed: false, locked: true, printNote: true, showResults: false });
  assert.equal(v.attempt, att);
  assert.deepEqual(flags(A.assessmentView(e.state, 'x1', null)), { concealed: true, locked: false, printNote: false, showResults: true });
});

test('a practice attempt shows the questions without locking or a print note', () => {
  const e = env();
  A.start(e.state, e.cx, 'x1', 'practice', null, T0, e.ids);
  assert.deepEqual(flags(A.assessmentView(e.state, 'x1', null)), { concealed: false, locked: false, printNote: false, showResults: false });
});

test('an opened finished attempt is shown for review; other attempt IDs are ignored', () => {
  const e = env();
  const done = A.start(e.state, e.cx, 'x2', 'timed', 5, T0, e.ids).attempt;
  A.submit(e.state, e.cx, done.attempt_id, T0 + 1000);
  const v = A.assessmentView(e.state, 'x2', done.attempt_id);
  assert.equal(v.review, done);
  assert.deepEqual(flags(v), { concealed: false, locked: false, printNote: false, showResults: true });
  assert.equal(A.assessmentView(e.state, 'x1', done.attempt_id).review, null, 'attempt of another assessment');
  assert.equal(A.assessmentView(e.state, 'x2', 'a-unknown').concealed, true);
  const running = A.start(e.state, e.cx, 'x2', 'timed', 5, T0 + 2000, e.ids).attempt;
  const w = A.assessmentView(e.state, 'x2', running.attempt_id);
  assert.equal(w.review, null, 'an attempt in progress is never a review');
  assert.equal(w.attempt, running);
  assert.equal(w.locked, true);
});

test('an expired attempt can be opened for review and is no longer locked', () => {
  const e = env();
  const att = A.start(e.state, e.cx, 'x1', 'timed', 1, T0, e.ids).attempt;
  A.reconcile(e.state, T0 + 60000);
  assert.equal(att.status, 'expired');
  const v = A.assessmentView(e.state, 'x1', att.attempt_id);
  assert.deepEqual(flags(v), { concealed: false, locked: false, printNote: false, showResults: true });
});

test('print CSS: questions print, task controls print only results, answers need the solutions option', () => {
  const screenOnly = mediaBlock('not print');
  assert.match(screenOnly, /\.is-concealed\s*\{\s*display:\s*none\s*!important;\s*\}/);
  const print = mediaBlock('print');
  assert.equal(print.includes('.is-concealed'), false, 'concealed questions are not hidden in print');
  assert.match(print, /\.task-controls\s*>\s*:not\(\.result\):not\(\.attempt-history\)\s*\{\s*display:\s*none\s*!important;\s*\}/);
  assert.match(print, /html:not\(\.print-solutions\) \[data-answer-bearing\],\s*html:not\(\.print-solutions\) \.assessment-results\s*\{\s*display:\s*none\s*!important;/);
  assert.match(print, /\.is-locked \[data-answer-bearing\],\s*html\.print-solutions \.is-locked \[data-answer-bearing\]\s*\{\s*display:\s*none\s*!important;/);
  for (const sel of ['.task-controls', '.assessment-results']) {
    assert.equal(new RegExp('^\\s*' + sel.replace('.', '\\.') + ',?\\s*$', 'm').test(print), false, sel + ' is not hidden wholesale');
  }
  assert.match(print, /html\.print-solutions \.reveal:not\(\[hidden\]\) > \.reveal-body\[hidden\]/);
});

test('table cells honour the renderer alignment classes', () => {
  for (const a of ['left', 'center', 'right']) {
    const re = new RegExp('th\\.align-' + a + ',\\s*td\\.align-' + a + '\\s*\\{\\s*text-align:\\s*' + a + ';\\s*\\}');
    assert.match(CSS, re, a);
  }
});
