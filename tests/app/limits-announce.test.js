'use strict';
// The one-minute start announcement and the limits on evidence references.

const test = require('node:test');
const assert = require('node:assert/strict');
const { app, registry, makeContext, idGen, labels, T0 } = require('./helpers');

const A = app.attempts;
const TK = app.tasks;
const S = app.state;

test('a one-minute attempt is announced in the singular, longer ones in the plural', () => {
  const en = labels('en');
  const sv = labels('sv');
  assert.equal(A.startedAnnouncement(en, 1), en('announce_started_one'));
  assert.equal(A.startedAnnouncement(en, 1), 'Timed attempt started. You have 1 minute.');
  assert.equal(A.startedAnnouncement(sv, 1), 'Provet har startat. Du har 1 minut.');
  assert.equal(A.startedAnnouncement(en, 2), 'Timed attempt started. You have 2 minutes.');
  assert.equal(A.startedAnnouncement(sv, 600), 'Provet har startat. Du har 600 minuter.');
  for (const lang of Object.keys(registry.baseline)) {
    const L = labels(lang);
    assert.ok(!/\{|1 minutes|1 minuter/.test(A.startedAnnouncement(L, 1)), lang);
  }
});

test('the duration limits allow exactly 1 to 600 whole minutes', () => {
  assert.equal(A.parseDurationMinutes('1'), 1);
  assert.equal(A.parseDurationMinutes(' 600 '), 600);
  for (const bad of ['0', '601', '1.5', '-1', '', 'ten', '1e2']) assert.equal(A.parseDurationMinutes(bad), null, bad);
});

test('evidence lines drop blank lines and carriage returns but keep the text of each line', () => {
  assert.deepEqual(TK.evidenceLines('a\r\n\r\n   \n  b c  \n\n'), ['a', '  b c  ']);
  assert.deepEqual(TK.evidenceLines(''), []);
  assert.deepEqual(TK.evidenceLines('only'), ['only']);
});

test('more than 100 evidence lines is a too_many problem; blank lines do not count', () => {
  const lines = (n) => Array.from({ length: n }, (_, i) => 'file-' + i + '.png');
  assert.equal(TK.evidenceProblem(lines(100).join('\n')), null);
  assert.equal(TK.evidenceProblem(lines(100).join('\n\n') + '\n\n'), null);
  assert.deepEqual(TK.evidenceProblem(lines(101).join('\n')), { reason: 'too_many', count: 101, max: 100 });
  assert.deepEqual(TK.evidenceProblem(lines(250).join('\r\n')), { reason: 'too_many', count: 250, max: 100 });
});

test('an evidence line longer than 1000 code points is a too_long problem', () => {
  assert.equal(TK.evidenceProblem('x'.repeat(1000)), null);
  assert.deepEqual(TK.evidenceProblem('ok\n' + 'x'.repeat(1001)), { reason: 'too_long', count: 1001, max: 1000, line: 1 });
  const astral = String.fromCodePoint(0x1f4f7);
  assert.equal(TK.evidenceProblem(astral.repeat(1000)), null, '1000 code points in 2000 UTF-16 units fit');
  assert.equal(TK.evidenceProblem(astral.repeat(1001)).count, 1001);
});

test('the evidence_too_many message is complete in both baseline languages', () => {
  for (const lang of Object.keys(registry.baseline)) {
    const L = labels(lang);
    const text = L('evidence_too_many', { count: 101, max: 100 });
    assert.ok(text.includes('101') && text.includes('100'), lang);
    assert.ok(!text.includes('{'), lang);
  }
  assert.deepEqual(registry.keys.evidence_too_many, ['count', 'max']);
});

test('the state layer agrees with the field check: 100 references are stored, 101 are refused', () => {
  const cx = makeContext('project');
  const state = S.emptyState(cx, T0);
  const ids = idGen();
  const refs = (n) => Array.from({ length: n }, (_, i) => 'photo-' + i + '.jpg');
  const ok = TK.setAnswer(state, cx, 't_proj', { kind: 'project_milestone', text: 'Report.', evidence_references: refs(100) }, T0, ids);
  assert.equal(ok.ok, true);
  const before = JSON.stringify(state.task_attempts);
  const bad = TK.setAnswer(state, cx, 't_proj', { kind: 'project_milestone', text: 'Report.', evidence_references: refs(101) }, T0 + 1, ids);
  assert.equal(bad.ok, false);
  assert.equal(bad.reason, 'invalid_answer');
  assert.equal(JSON.stringify(state.task_attempts), before, 'nothing changed, nothing truncated');
  assert.equal(TK.evidenceProblem(refs(101).join('\n')).reason, 'too_many');
});
