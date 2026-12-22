'use strict';
// Numeric parsing and automatic grading.

const test = require('node:test');
const assert = require('node:assert/strict');
const { app, makeCourse } = require('./helpers');

const { parseNumeric, compareNumeric } = app.numeric;
const { gradeTask, summarizeAttempt } = app.grading;

const course = makeCourse();
const task = (id) => course.tasks.find((t) => t.id === id);

function numericTask(expected, absTol, relTol, allowSci) {
  return {
    id: 'q', kind: 'numeric', role: 'application',
    answer_spec: { unit_label: null, allow_scientific_notation: !!allowSci },
    grading: { method: 'automatic', max_points: 2, rule: { type: 'numeric', expected, absolute_tolerance: absTol, relative_tolerance: relTol } }
  };
}

const num = (raw) => ({ kind: 'numeric', raw });
const grade = (t, raw) => gradeTask(t, num(raw)).result;

test('parseNumeric accepts plain decimals with point or comma', () => {
  const cases = [['2.5', 2.5], ['2,5', 2.5], [' 2.5 ', 2.5], ['+3', 3], ['-0.5', -0.5], ['1.', 1], ['.5', 0.5], [',5', 0.5], ['007', 7], ['-0', -0]];
  for (const [raw, value] of cases) {
    const r = parseNumeric(raw, false);
    assert.equal(r.status, 'ok', raw);
    assert.ok(Object.is(r.value, value), raw + ' -> ' + r.value);
  }
});

test('parseNumeric reports empty input', () => {
  assert.deepEqual(parseNumeric('', false), { status: 'empty' });
  assert.deepEqual(parseNumeric('   ', true), { status: 'empty' });
  assert.deepEqual(parseNumeric('\t\n', false), { status: 'empty' });
});

test('parseNumeric rejects malformed text, thousands separators, trailing text and non-finite words', () => {
  const bad = ['1,000.5', '1.000,5', '1 000', '1e', '0x10', 'Infinity', '-Infinity', 'NaN', 'nan', 'inf', 'abc', '2.5 m', '2.5m',
    'm 2.5', '1+1', '1..2', '1,2,3', '--1', '+-1', '.', ',', '1_000', '١', '1e5e5', '(1)', '1/2'];
  for (const raw of bad) {
    const r = parseNumeric(raw, true);
    assert.equal(r.status, 'invalid', JSON.stringify(raw));
  }
  assert.equal(parseNumeric(12, false).status, 'invalid');
  assert.equal(parseNumeric(null, false).reason, 'type');
});

test('parseNumeric applies the scientific notation policy', () => {
  assert.deepEqual(parseNumeric('1.5e3', false), { status: 'invalid', reason: 'exponent_not_allowed' });
  assert.deepEqual(parseNumeric('1.5e3', true), { status: 'ok', value: 1500 });
  assert.deepEqual(parseNumeric('1E-3', true), { status: 'ok', value: 0.001 });
  assert.deepEqual(parseNumeric('2,5e2', true), { status: 'ok', value: 250 });
  assert.deepEqual(parseNumeric('-4e+2', true), { status: 'ok', value: -400 });
});

test('parseNumeric rejects overflow and underflow instead of rounding to infinity or zero', () => {
  assert.deepEqual(parseNumeric('1e400', true), { status: 'invalid', reason: 'overflow' });
  assert.deepEqual(parseNumeric('-1e400', true), { status: 'invalid', reason: 'overflow' });
  assert.deepEqual(parseNumeric('1' + '0'.repeat(400), false), { status: 'invalid', reason: 'overflow' });
  assert.deepEqual(parseNumeric('1e-400', true), { status: 'invalid', reason: 'underflow' });
  assert.deepEqual(parseNumeric('0e-400', true), { status: 'ok', value: 0 });
});

test('zero tolerance requires exact equality', () => {
  const t = task('t_sci');
  assert.equal(grade(t, '1500'), 'correct');
  assert.equal(grade(t, '1500.0'), 'correct');
  assert.equal(grade(t, '1.5e3'), 'correct');
  assert.equal(grade(t, '1,5E3'), 'correct');
  assert.equal(grade(t, '1500.0000001'), 'incorrect');
  assert.equal(grade(t, '1499.9999999'), 'incorrect');
  const zero = numericTask(0, 0, 0, true);
  assert.equal(grade(zero, '0'), 'correct');
  assert.equal(grade(zero, '-0'), 'correct');
  assert.equal(grade(zero, '0,0'), 'correct');
  assert.equal(grade(zero, '1e-300'), 'incorrect');
});

test('near-zero expected values use the absolute tolerance', () => {
  const t = numericTask(0, 1e-9, 0.01, true);
  assert.equal(grade(t, '5e-10'), 'correct');
  assert.equal(grade(t, '-1e-9'), 'correct');
  assert.equal(grade(t, '2e-9'), 'incorrect');
  assert.equal(grade(t, '0.000000002'), 'incorrect');
});

test('tiny tolerances keep their meaning', () => {
  const t = numericTask(1e-20, 0, 1e-6, true);
  assert.equal(grade(t, '1.0000005e-20'), 'correct');
  assert.equal(grade(t, '1.000002e-20'), 'incorrect');
  const fine = numericTask(0.3, 1e-15, 0, false);
  assert.equal(grade(fine, '0.3'), 'correct');
  assert.equal(grade(fine, '0.300000000000001'), 'correct');
  assert.equal(grade(fine, '0.30000000000001'), 'incorrect');
});

test('exact boundaries are accepted and values just outside are rejected', () => {
  const t = task('t_num');
  assert.equal(grade(t, '9.81'), 'correct');
  assert.equal(grade(t, '9,81'), 'correct');
  assert.equal(grade(t, '9.80'), 'correct');
  assert.equal(grade(t, '9.82'), 'correct');
  assert.equal(grade(t, '9.7999'), 'incorrect');
  assert.equal(grade(t, '9.8201'), 'incorrect');
  const rel = numericTask(200, 0, 0.05, false);
  assert.equal(grade(rel, '190'), 'correct');
  assert.equal(grade(rel, '210'), 'correct');
  assert.equal(grade(rel, '189.99'), 'incorrect');
});

test('negative expected values', () => {
  const t = numericTask(-2.5, 0.1, 0, false);
  assert.equal(grade(t, '-2.5'), 'correct');
  assert.equal(grade(t, '-2.4'), 'correct');
  assert.equal(grade(t, '-2,6'), 'correct');
  assert.equal(grade(t, '2.5'), 'incorrect');
  assert.equal(grade(t, '-2.61'), 'incorrect');
});

test('clearly outside values are incorrect and earn zero points', () => {
  const g = gradeTask(task('t_num'), num('100'));
  assert.deepEqual([g.result, g.points, g.max_points], ['incorrect', 0, 1]);
});

test('numeric task grades blank, malformed, forbidden exponent, trailing text, separators and overflow', () => {
  const t = task('t_num');
  assert.equal(grade(t, ''), 'unanswered');
  assert.equal(grade(t, '   '), 'unanswered');
  assert.equal(gradeTask(t, null).result, 'unanswered');
  assert.equal(grade(t, 'abc'), 'invalid');
  assert.equal(grade(t, '9.81e0'), 'invalid');
  assert.equal(grade(t, '9.81 m/s2'), 'invalid');
  assert.equal(grade(t, '1,000.5'), 'invalid');
  assert.equal(grade(t, 'NaN'), 'invalid');
  assert.equal(grade(t, 'Infinity'), 'invalid');
  assert.equal(grade(task('t_sci'), '1e400'), 'invalid');
  const g = gradeTask(t, num('abc'));
  assert.equal(g.points, 0);
});

test('changing a correct value to unparsable text grades the new text as invalid', () => {
  const t = task('t_num');
  const answer = num('10');
  const tenTask = numericTask(10, 0, 0, false);
  assert.equal(gradeTask(tenTask, answer).result, 'correct');
  answer.raw = 'abc';
  const g = gradeTask(tenTask, answer);
  assert.equal(g.result, 'invalid');
  assert.equal(g.points, 0);
  assert.equal(gradeTask(t, num('9.81')).points, 1);
  assert.equal(gradeTask(t, num('9.81x')).points, 0);
});

test('compareNumeric refuses non-finite rules and inputs', () => {
  assert.deepEqual(compareNumeric(1, { expected: Infinity, absolute_tolerance: 0, relative_tolerance: 0 }), { ok: false });
  assert.deepEqual(compareNumeric(NaN, { expected: 1, absolute_tolerance: 0, relative_tolerance: 0 }), { ok: false });
  assert.deepEqual(compareNumeric(1, { expected: 1, absolute_tolerance: -1, relative_tolerance: 0 }), { ok: false });
  assert.deepEqual(compareNumeric(1.7e308, { expected: -1.7e308, absolute_tolerance: 1, relative_tolerance: 0 }), { ok: false });
});

test('single choice grading', () => {
  const t = task('t_sc');
  const sc = (id) => gradeTask(t, { kind: 'single_choice', option_id: id });
  assert.deepEqual([sc('b').result, sc('b').points], ['correct', 1]);
  assert.deepEqual([sc('a').result, sc('a').points], ['incorrect', 0]);
  assert.equal(sc(null).result, 'unanswered');
  assert.equal(sc('zz').result, 'invalid');
  assert.equal(gradeTask(t, { kind: 'numeric', raw: 'b' }).result, 'invalid');
  assert.equal(gradeTask(t, null).result, 'unanswered');
});

test('multiple choice grading uses exact sets and rejects duplicates', () => {
  const t = task('t_mc');
  const mc = (ids) => gradeTask(t, { kind: 'multiple_choice', option_ids: ids });
  assert.deepEqual([mc(['a', 'c']).result, mc(['a', 'c']).points], ['correct', 2]);
  assert.equal(mc(['c', 'a']).result, 'correct');
  assert.equal(mc(['a']).result, 'incorrect');
  assert.equal(mc(['a', 'c', 'd']).result, 'incorrect');
  assert.equal(mc(['b', 'd']).result, 'incorrect');
  assert.equal(mc([]).result, 'unanswered');
  assert.equal(mc(['a', 'a']).result, 'invalid');
  assert.equal(mc(['a', 'c', 'a']).result, 'invalid');
  assert.equal(mc(['x']).result, 'invalid');
  assert.equal(gradeTask(t, { kind: 'multiple_choice', option_ids: 'a' }).result, 'invalid');
});

test('open answers are never graded', () => {
  const t = task('t_open');
  assert.deepEqual(gradeTask(t, { kind: 'open_response', text: 'My answer' }), { result: 'not_graded', points: null, max_points: null, automatic: false });
  assert.equal(gradeTask(t, { kind: 'open_response', text: '  ' }).result, 'unanswered');
  assert.equal(gradeTask(task('t_code'), { kind: 'code_submission', text: '', evidence_notes: 'ran it' }).result, 'not_graded');
});

test('summarizeAttempt totals only automatic points and counts states', () => {
  const attempt = {
    task_order: ['e1', 'e2', 'e3'],
    answers: { e1: { kind: 'single_choice', option_id: 'a' }, e2: { kind: 'numeric', raw: '2,5x' }, e3: { kind: 'open_response', text: 'An essay' } }
  };
  const s = summarizeAttempt(course, attempt);
  assert.equal(s.auto_earned, 1);
  assert.equal(s.auto_available, 4);
  assert.equal(s.auto_count, 2);
  assert.equal(s.manual_count, 1);
  assert.equal(s.invalid, 1);
  assert.equal(s.manual_answered, 1);
  assert.equal(s.unanswered, 0);
  assert.equal(s.manual_unanswered, 0);
  // unanswered and invalid count automatically graded questions only; a blank open question is counted apart.
  delete attempt.answers.e3;
  const blankOpen = summarizeAttempt(course, attempt);
  assert.deepEqual([blankOpen.unanswered, blankOpen.invalid, blankOpen.manual_unanswered, blankOpen.manual_answered], [0, 1, 1, 0]);
  delete attempt.answers.e1;
  const blankBoth = summarizeAttempt(course, attempt);
  assert.deepEqual([blankBoth.unanswered, blankBoth.invalid, blankBoth.manual_unanswered, blankBoth.correct], [1, 1, 1, 0]);
  const empty = summarizeAttempt(course, { task_order: ['e1', 'e2', 'e3'], answers: {} });
  assert.deepEqual([empty.unanswered, empty.invalid, empty.manual_unanswered, empty.manual_answered, empty.auto_earned], [2, 0, 1, 0, 0]);
});

test('labels format placeholders, numbers and lists per language', () => {
  const { createLabeler, format } = app.labels;
  assert.equal(format('{a} of {b}', { a: 1, b: 2 }), '1 of 2');
  assert.equal(format('{a} {missing}', { a: 'x' }), 'x {missing}');
  const sv = createLabeler(require('./helpers').registry.baseline.sv);
  assert.equal(sv.num(2.5), '2,5');
  assert.equal(sv.list(['a', 'b']), 'a, b');
  const en = createLabeler(require('./helpers').registry.baseline.en);
  assert.equal(en.num(0.1 + 0.2), '0.3');
  assert.equal(en('objective_subtotal', { correct: 1, total: 2 }), 'Correct on automatically checked questions: 1 of 2');
  assert.equal(en.remaining(61000), '01:01');
  assert.equal(en.remaining(3600000), '1:00:00');
  assert.equal(en.remaining(-5), '00:00');
});
