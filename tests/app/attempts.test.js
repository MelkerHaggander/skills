'use strict';
// Timed and practice assessment attempts and untimed task attempts,
// all with an injected clock and deterministic IDs.

const test = require('node:test');
const assert = require('node:assert/strict');
const { app, makeContext, idGen, T0, clone } = require('./helpers');

const A = app.attempts;
const S = app.state;
const TASKS = app.tasks;
const MIN = 60000;

function fresh(mode) {
  const cx = makeContext(mode);
  return { cx, state: S.emptyState(cx, T0), ids: idGen() };
}

function startTimed(env, minutes, at) {
  return A.start(env.state, env.cx, 'x1', 'timed', minutes === undefined ? 30 : minutes, at === undefined ? T0 : at, env.ids);
}

function roundTrip(env, at) {
  const text = S.serialize(env.state, at);
  const r = S.parseState(text, env.cx);
  assert.equal(r.ok, true, r.detail);
  return r.state;
}

test('starting a timed attempt records an absolute deadline and the full task order', () => {
  const env = fresh();
  const r = startTimed(env, 30);
  assert.equal(r.ok, true);
  const a = r.attempt;
  assert.equal(a.status, 'in_progress');
  assert.equal(a.mode, 'timed');
  assert.equal(a.started_at_ms, T0);
  assert.equal(a.duration_seconds, 1800);
  assert.equal(a.deadline_ms, T0 + 30 * MIN);
  assert.equal(a.completed_at_ms, null);
  assert.deepEqual(a.task_order, ['e1', 'e2', 'e3']);
  assert.equal(a.timing_status, 'normal');
  assert.match(a.attempt_id, /^a-[0-9a-f]{32}$/);
  roundTrip(env, T0 + 1);
});

test('a second start for the same assessment does not create a duplicate', () => {
  const env = fresh();
  assert.equal(startTimed(env).ok, true);
  const again = startTimed(env, 30, T0 + 5);
  assert.equal(again.ok, false);
  assert.equal(again.reason, 'in_progress');
  const practice = A.start(env.state, env.cx, 'x1', 'practice', null, T0 + 6, env.ids);
  assert.equal(practice.reason, 'in_progress');
  assert.equal(env.state.assessment_attempts.length, 1);
});

test('only one timed attempt may be in progress in the whole course', () => {
  const env = fresh();
  assert.equal(startTimed(env).ok, true);
  const other = A.start(env.state, env.cx, 'x2', 'timed', 20, T0 + 10, env.ids);
  assert.equal(other.ok, false);
  assert.equal(other.reason, 'timed_elsewhere');
  assert.equal(other.attempt.assessment_id, 'x1');
  const practice = A.start(env.state, env.cx, 'x2', 'practice', null, T0 + 10, env.ids);
  assert.equal(practice.ok, true);
  assert.equal(env.state.assessment_attempts.length, 2);
  roundTrip(env, T0 + 11);
});

test('durations must be whole minutes from 1 to 600', () => {
  for (const bad of [0, 601, '1.5', 'abc', '', ' ', '-5', '1e2', null, '30 min', 2.5, -1]) {
    const env = fresh();
    const r = startTimed(env, bad);
    assert.equal(r.ok, false, String(bad));
    assert.equal(r.reason, 'duration_invalid', String(bad));
    assert.equal(env.state.assessment_attempts.length, 0);
  }
  for (const good of [1, '600', ' 45 ', 600]) {
    const env = fresh();
    assert.equal(startTimed(env, good).ok, true, String(good));
  }
});

test('answer updates before the deadline are kept even when not gradable', () => {
  const env = fresh();
  const a = startTimed(env).attempt;
  const r = A.update(env.state, env.cx, a.attempt_id, 'e2', { kind: 'numeric', raw: 'abc' }, T0 + 10 * MIN);
  assert.equal(r.ok, true);
  assert.deepEqual(a.answers.e2, { kind: 'numeric', raw: 'abc' });
  const bad = A.update(env.state, env.cx, a.attempt_id, 'e1', { kind: 'single_choice', option_id: 'zz' }, T0 + 11 * MIN);
  assert.equal(bad.ok, false);
  assert.equal(bad.reason, 'invalid_answer');
  const foreign = A.update(env.state, env.cx, a.attempt_id, 't_sc', { kind: 'single_choice', option_id: 'a' }, T0 + 11 * MIN);
  assert.equal(foreign.reason, 'unknown_task');
});

test('an update at or after the deadline expires the attempt first and is not accepted', () => {
  for (const offset of [0, 1, 5 * MIN]) {
    const env = fresh();
    const a = startTimed(env).attempt;
    A.update(env.state, env.cx, a.attempt_id, 'e1', { kind: 'single_choice', option_id: 'a' }, T0 + MIN);
    const r = A.update(env.state, env.cx, a.attempt_id, 'e1', { kind: 'single_choice', option_id: 'b' }, a.deadline_ms + offset);
    assert.equal(r.ok, false);
    assert.equal(r.reason, 'expired');
    assert.equal(a.status, 'expired');
    assert.equal(a.completed_at_ms, a.deadline_ms);
    assert.equal(a.answers.e1.option_id, 'a');
    roundTrip(env, a.deadline_ms + offset + 1);
  }
});

test('submit before the deadline finalizes as submitted', () => {
  const env = fresh();
  const a = startTimed(env).attempt;
  A.update(env.state, env.cx, a.attempt_id, 'e1', { kind: 'single_choice', option_id: 'a' }, T0 + MIN);
  const r = A.submit(env.state, env.cx, a.attempt_id, T0 + 2 * MIN);
  assert.deepEqual([r.ok, r.changed, a.status, a.completed_at_ms], [true, true, 'submitted', T0 + 2 * MIN]);
  const sum = app.grading.summarizeAttempt(env.cx, a);
  assert.equal(sum.auto_earned, 1);
  roundTrip(env, T0 + 3 * MIN);
});

test('submit at or after the deadline finalizes as expired and keeps accepted answers', () => {
  const env = fresh();
  const a = startTimed(env, 1).attempt;
  A.update(env.state, env.cx, a.attempt_id, 'e3', { kind: 'open_response', text: 'Draft' }, T0 + 30000);
  const r = A.submit(env.state, env.cx, a.attempt_id, a.deadline_ms);
  assert.equal(r.ok, true);
  assert.equal(a.status, 'expired');
  assert.equal(a.completed_at_ms, a.deadline_ms);
  assert.equal(a.answers.e3.text, 'Draft');
  roundTrip(env, a.deadline_ms + 1);
});

test('abandon keeps the record as abandoned', () => {
  const env = fresh();
  const a = startTimed(env).attempt;
  A.update(env.state, env.cx, a.attempt_id, 'e1', { kind: 'single_choice', option_id: 'b' }, T0 + MIN);
  const r = A.abandon(env.state, env.cx, a.attempt_id, T0 + 3 * MIN);
  assert.equal(r.ok, true);
  assert.equal(a.status, 'abandoned');
  assert.equal(a.completed_at_ms, T0 + 3 * MIN);
  assert.equal(env.state.assessment_attempts.length, 1);
  assert.equal(a.answers.e1.option_id, 'b');
  roundTrip(env, T0 + 4 * MIN);
});

test('finalization is idempotent for terminal attempts', () => {
  const env = fresh();
  const a = startTimed(env).attempt;
  A.submit(env.state, env.cx, a.attempt_id, T0 + MIN);
  const snapshot = clone(a);
  for (const fn of [A.submit, A.abandon]) {
    const r = fn(env.state, env.cx, a.attempt_id, a.deadline_ms + MIN);
    assert.deepEqual([r.ok, r.changed], [true, false]);
  }
  assert.deepEqual(clone(a), snapshot);
  const rec = A.reconcile(env.state, a.deadline_ms + 10 * MIN);
  assert.deepEqual(rec.expired, []);
  assert.equal(a.status, 'submitted');
  const upd = A.update(env.state, env.cx, a.attempt_id, 'e1', { kind: 'single_choice', option_id: 'a' }, T0 + 2 * MIN);
  assert.equal(upd.reason, 'terminal');
});

test('restoring an overdue attempt expires it at its original deadline', () => {
  const env = fresh();
  const a = startTimed(env, 10).attempt;
  A.update(env.state, env.cx, a.attempt_id, 'e1', { kind: 'single_choice', option_id: 'a' }, T0 + MIN);
  const restored = roundTrip(env, T0 + 2 * MIN);
  const rec = A.reconcile(restored, T0 + 3 * 60 * MIN);
  assert.equal(rec.expired.length, 1);
  const r = restored.assessment_attempts[0];
  assert.equal(r.status, 'expired');
  assert.equal(r.completed_at_ms, T0 + 10 * MIN);
  assert.equal(r.deadline_ms, T0 + 10 * MIN);
  assert.equal(r.answers.e1.option_id, 'a');
});

test('restoring before the deadline keeps the original deadline', () => {
  const env = fresh();
  startTimed(env, 10);
  const restored = roundTrip(env, T0 + MIN);
  const rec = A.reconcile(restored, T0 + 5 * MIN);
  assert.deepEqual([rec.expired.length, rec.flagged.length], [0, 0]);
  assert.equal(restored.assessment_attempts[0].deadline_ms, T0 + 10 * MIN);
  assert.equal(restored.assessment_attempts[0].status, 'in_progress');
});

test('a retake creates a new attempt and keeps the history', () => {
  const env = fresh();
  const first = startTimed(env).attempt;
  A.submit(env.state, env.cx, first.attempt_id, T0 + MIN);
  const snapshot = clone(first);
  const second = A.retake(env.state, env.cx, 'x1', 'timed', 15, T0 + 2 * MIN, env.ids);
  assert.equal(second.ok, true);
  assert.notEqual(second.attempt.attempt_id, first.attempt_id);
  assert.equal(env.state.assessment_attempts.length, 2);
  assert.deepEqual(clone(env.state.assessment_attempts[0]), snapshot);
  const practice = A.submit(env.state, env.cx, second.attempt.attempt_id, T0 + 3 * MIN);
  assert.equal(practice.ok, true);
  assert.equal(A.retake(env.state, env.cx, 'x1', 'practice', null, T0 + 4 * MIN, env.ids).ok, true);
  assert.equal(env.state.assessment_attempts.length, 3);
  roundTrip(env, T0 + 5 * MIN);
});

test('practice attempts have no deadline and record support', () => {
  const env = fresh();
  const r = A.start(env.state, env.cx, 'x1', 'practice', 'ignored', T0, env.ids);
  assert.equal(r.ok, true);
  const a = r.attempt;
  assert.deepEqual([a.duration_seconds, a.deadline_ms, a.timing_status], [null, null, 'not_applicable']);
  assert.deepEqual(A.reconcile(env.state, T0 + 1e9).expired, []);
  assert.equal(a.status, 'in_progress');
  const s1 = A.recordSupport(env.state, env.cx, a.attempt_id, 'e1', { type: 'hint', index: 1 }, T0 + 1);
  assert.deepEqual([s1.ok, s1.changed], [true, true]);
  const s2 = A.recordSupport(env.state, env.cx, a.attempt_id, 'e1', { type: 'hint', index: 1 }, T0 + 2);
  assert.deepEqual([s2.ok, s2.changed], [true, false]);
  A.recordSupport(env.state, env.cx, a.attempt_id, 'e1', { type: 'solution' }, T0 + 3);
  assert.deepEqual(a.support_used.e1, [{ type: 'hint', index: 1 }, { type: 'solution' }]);
  assert.equal(A.recordSupport(env.state, env.cx, a.attempt_id, 'e1', { type: 'hint', index: 7 }, T0 + 4).reason, 'invalid_support');
  A.update(env.state, env.cx, a.attempt_id, 'e1', { kind: 'single_choice', option_id: 'a' }, T0 + 1e8);
  assert.equal(A.submit(env.state, env.cx, a.attempt_id, T0 + 1e9).ok, true);
  assert.equal(a.status, 'submitted');
  roundTrip(env, T0 + 1e9 + 1);
});

test('timed attempts never record support', () => {
  const env = fresh();
  const a = startTimed(env).attempt;
  const r = A.recordSupport(env.state, env.cx, a.attempt_id, 'e1', { type: 'solution' }, T0 + 1);
  assert.equal(r.ok, false);
  assert.equal(r.reason, 'timed');
  assert.deepEqual(Object.keys(a.support_used), []);
});

test('clock discontinuity: backward jumps over 120 s mark timing unreliable, forward jumps do not', () => {
  assert.equal(A.detectClockJump(T0, 1000, T0 + 10000 - 200000, 11000), true);
  assert.equal(A.detectClockJump(T0, 1000, T0 + 10000 - 60000, 11000), false);
  assert.equal(A.detectClockJump(T0, 1000, T0 + 3600000, 11000), false);
  const env = fresh();
  const timed = startTimed(env).attempt;
  const practice = A.start(env.state, env.cx, 'x2', 'practice', null, T0, env.ids).attempt;
  const changed = A.markTimingUnreliable(env.state);
  assert.deepEqual(changed.map((a) => a.attempt_id), [timed.attempt_id]);
  assert.equal(timed.timing_status, 'unreliable');
  assert.equal(practice.timing_status, 'not_applicable');
  assert.equal(timed.deadline_ms, T0 + 30 * MIN);
  roundTrip(env, T0 + 1);
});

test('a restored attempt that finds the clock before its start is flagged, not extended', () => {
  const env = fresh();
  const a = startTimed(env).attempt;
  const rec = A.reconcile(env.state, T0 - 10 * MIN);
  assert.equal(rec.flagged.length, 1);
  assert.equal(a.status, 'in_progress');
  assert.equal(a.timing_status, 'unreliable');
  assert.equal(a.deadline_ms, T0 + 30 * MIN);
  const r = A.submit(env.state, env.cx, a.attempt_id, T0 - 5 * MIN);
  assert.equal(r.ok, true);
  assert.equal(a.completed_at_ms, T0);
  roundTrip(env, T0 + 1);
});

// Run the once-per-second timer from `from` to the deadline and collect [threshold, remaining ms].
function milestonesHeard(att, from, last) {
  const heard = [];
  let mark = last === undefined ? Infinity : last;
  for (let t = from; t < att.deadline_ms; t += 1000) {
    const step = A.milestoneStep(att, t, mark);
    mark = step.last;
    if (step.announce !== null) heard.push([step.announce, att.deadline_ms - t]);
  }
  return heard;
}

test('timer milestones: 10, 5 and 1 minute(s) left, each announced once when reached', () => {
  const env = fresh();
  const a = startTimed(env, 30).attempt;
  assert.deepEqual(milestonesHeard(a, T0), [[10, 10 * MIN], [5, 5 * MIN], [1, MIN]]);
});

test('timer milestones: only thresholds below the duration are announced', () => {
  const ten = startTimed(fresh(), 10).attempt;
  assert.deepEqual(milestonesHeard(ten, T0), [[5, 5 * MIN], [1, MIN]]);
  const two = startTimed(fresh(), 2).attempt;
  assert.deepEqual(milestonesHeard(two, T0), [[1, MIN]]);
  const one = startTimed(fresh(), 1).attempt;
  assert.deepEqual(milestonesHeard(one, T0), []);
});

test('timer milestones: a threshold found late is recorded without announcing a wrong time', () => {
  const env = fresh();
  const a = startTimed(env, 30).attempt;
  const end = a.deadline_ms;
  // A tick a little late still announces the threshold it crossed.
  assert.deepEqual(A.milestoneStep(a, end - 10 * MIN + 2000, Infinity), { last: 10, announce: 10 });
  // The page was frozen from 12 to 3 minutes left: 10 and 5 are recorded, nothing is said.
  assert.deepEqual(A.milestoneStep(a, end - 12 * MIN, Infinity), { last: Infinity, announce: null });
  const late = A.milestoneStep(a, end - 3 * MIN, Infinity);
  assert.deepEqual(late, { last: 5, announce: null });
  // The next threshold is still announced on time, once.
  assert.deepEqual(milestonesHeard(a, end - 3 * MIN + 1000, late.last), [[1, MIN]]);
  // A version loaded with 63 s left (another tab) says nothing until the 1-minute threshold.
  assert.deepEqual(milestonesHeard(a, end - 63000, Infinity), [[1, MIN]]);
});

test('untimed tasks: a draft is created on first input and finalized by checking', () => {
  const env = fresh();
  const r1 = TASKS.setAnswer(env.state, env.cx, 't_num', { kind: 'numeric', raw: '9' }, T0, env.ids);
  assert.deepEqual([r1.ok, r1.created, r1.attempt.status], [true, true, 'draft']);
  const r2 = TASKS.setAnswer(env.state, env.cx, 't_num', { kind: 'numeric', raw: '9.81' }, T0 + 1000, env.ids);
  assert.deepEqual([r2.ok, r2.created], [true, false]);
  assert.equal(env.state.task_attempts.length, 1);
  const f = TASKS.finalize(env.state, env.cx, 't_num', T0 + 2000);
  assert.equal(f.ok, true);
  assert.equal(f.grade.result, 'correct');
  assert.equal(r1.attempt.status, 'finalized');
  assert.equal(r1.attempt.updated_at_ms, T0 + 2000);
  roundTrip(env, T0 + 3000);
});

test('untimed tasks: empty answers are not finalized and exam tasks are refused', () => {
  const env = fresh();
  TASKS.setAnswer(env.state, env.cx, 't_num', { kind: 'numeric', raw: '   ' }, T0, env.ids);
  assert.equal(TASKS.finalize(env.state, env.cx, 't_num', T0 + 1).reason, 'empty');
  assert.equal(TASKS.setAnswer(env.state, env.cx, 'e1', { kind: 'single_choice', option_id: 'a' }, T0, env.ids).reason, 'exam_task');
  assert.equal(TASKS.finalize(env.state, env.cx, 't_sc', T0).reason, 'no_draft');
});

test('untimed tasks: a retry starts with an empty answer and keeps the earlier attempt', () => {
  const env = fresh();
  TASKS.setAnswer(env.state, env.cx, 't_sc', { kind: 'single_choice', option_id: 'a' }, T0, env.ids);
  TASKS.finalize(env.state, env.cx, 't_sc', T0 + 1);
  const again = TASKS.retry(env.state, env.cx, 't_sc', T0 + 2, env.ids);
  assert.equal(again.ok, true);
  assert.deepEqual(again.attempt.answer, { kind: 'single_choice', option_id: null });
  assert.equal(TASKS.attemptsFor(env.state, 't_sc').length, 2);
  assert.equal(TASKS.retry(env.state, env.cx, 't_sc', T0 + 3, env.ids).reason, 'not_finalized');
  roundTrip(env, T0 + 4);
});

test('untimed tasks: an open answer is never handed in; it stays one text that can be edited', () => {
  const env = fresh();
  const first = TASKS.setAnswer(env.state, env.cx, 't_open', { kind: 'open_response', text: 'First version' }, T0, env.ids).attempt;
  assert.equal(TASKS.finalize(env.state, env.cx, 't_open', T0 + 1).reason, 'open_answer');
  assert.equal(TASKS.retry(env.state, env.cx, 't_open', T0 + 2, env.ids).reason, 'not_finalized');
  const second = TASKS.setAnswer(env.state, env.cx, 't_open', { kind: 'open_response', text: 'Second version' }, T0 + 3, env.ids).attempt;
  assert.equal(second.attempt_id, first.attempt_id);
  assert.deepEqual(TASKS.attemptsFor(env.state, 't_open').map((a) => [a.status, a.answer.text]), [['draft', 'Second version']]);
  roundTrip(env, T0 + 4);
});

test('untimed tasks: a reveal after finalizing starts a new supported draft', () => {
  const env = fresh();
  TASKS.setAnswer(env.state, env.cx, 't_num', { kind: 'numeric', raw: '5' }, T0, env.ids);
  TASKS.finalize(env.state, env.cx, 't_num', T0 + 1);
  const r = TASKS.recordSupport(env.state, env.cx, 't_num', { type: 'solution' }, T0 + 2, env.ids);
  assert.deepEqual([r.ok, r.created, r.changed], [true, true, true]);
  const list = TASKS.attemptsFor(env.state, 't_num');
  assert.equal(list.length, 2);
  assert.deepEqual(list[0].support_used, []);
  assert.deepEqual(list[1].support_used, [{ type: 'solution' }]);
  assert.equal(list[1].status, 'draft');
  const again = TASKS.recordSupport(env.state, env.cx, 't_num', { type: 'hint', index: 0 }, T0 + 3, env.ids);
  assert.deepEqual([again.created, again.changed], [false, true]);
  const dup = TASKS.recordSupport(env.state, env.cx, 't_num', { type: 'hint', index: 0 }, T0 + 4, env.ids);
  assert.deepEqual([dup.created, dup.changed], [false, false]);
  const first = TASKS.recordSupport(env.state, env.cx, 't_sc', { type: 'hint', index: 0 }, T0 + 5, env.ids);
  assert.deepEqual([first.created, first.attempt.status], [true, 'draft']);
  roundTrip(env, T0 + 6);
});

test('record IDs use 32 lowercase hex digits from crypto.getRandomValues', () => {
  const id = app.ids.newRecordId('a');
  assert.match(id, /^a-[0-9a-f]{32}$/);
  assert.match(app.ids.newRecordId('r'), /^r-[0-9a-f]{32}$/);
  assert.notEqual(app.ids.newRecordId('a'), id);
  assert.equal(app.ids.newRecordId('a', (b) => b.fill(255)), 'a-' + 'f'.repeat(32));
});
