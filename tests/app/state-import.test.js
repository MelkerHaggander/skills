'use strict';
// State validation, export and import: a backup round trips, and a file that does not fit is refused whole.

const test = require('node:test');
const assert = require('node:assert/strict');
const { app, makeContext, makeCourse, makeManifest, idGen, T0, HASH, clone } = require('./helpers');

const S = app.state;
const A = app.attempts;
const TK = app.tasks;
const P = app.progress;
const ST = app.storage;
const MIN = 60000;

// A state that uses every record type, built through the same functions the UI calls.
function richState(mode) {
  const cx = makeContext(mode);
  const ids = idGen();
  const state = S.emptyState(cx, T0);
  let t = T0;
  const tick = () => (t += 1000);
  TK.setAnswer(state, cx, 't_sc', { kind: 'single_choice', option_id: 'b' }, tick(), ids);
  TK.finalize(state, cx, 't_sc', tick());
  TK.retry(state, cx, 't_sc', tick(), ids);
  TK.setAnswer(state, cx, 't_mc', { kind: 'multiple_choice', option_ids: ['c', 'a'] }, tick(), ids);
  TK.recordSupport(state, cx, 't_num', { type: 'hint', index: 1 }, tick(), ids);
  TK.setAnswer(state, cx, 't_num', { kind: 'numeric', raw: '9,81' }, tick(), ids);
  TK.finalize(state, cx, 't_num', tick());
  TK.setAnswer(state, cx, 't_open', { kind: 'open_response', text: 'g is about 9.81 m/s2. ```code``` <b>bold</b> {"__proto__": 1}' }, tick(), ids);
  TK.setAnswer(state, cx, 't_code', { kind: 'code_submission', text: 'print(9.81)', evidence_notes: 'Printed 9.81' }, tick(), ids);
  TK.setAnswer(state, cx, 't_prac', { kind: 'practical_evidence', text: 'Dropped a ball', observations: { temperature: '21 C', color: '' } }, tick(), ids);
  TK.setAnswer(state, cx, 't_proj', { kind: 'project_milestone', text: 'Report draft', evidence_references: ['report.pdf', 'photo 1'] }, tick(), ids);
  const timed = A.start(state, cx, 'x1', 'timed', 30, tick(), ids).attempt;
  A.update(state, cx, timed.attempt_id, 'e1', { kind: 'single_choice', option_id: 'a' }, tick());
  A.update(state, cx, timed.attempt_id, 'e2', { kind: 'numeric', raw: '2,52' }, tick());
  A.update(state, cx, timed.attempt_id, 'e3', { kind: 'open_response', text: 'Exam essay' }, tick());
  A.submit(state, cx, timed.attempt_id, tick());
  const practice = A.start(state, cx, 'x1', 'practice', null, tick(), ids).attempt;
  A.recordSupport(state, cx, practice.attempt_id, 'e2', { type: 'solution' }, tick());
  A.update(state, cx, practice.attempt_id, 'e2', { kind: 'numeric', raw: '2.5' }, tick());
  A.abandon(state, cx, practice.attempt_id, tick());
  const active = A.start(state, cx, 'x2', 'timed', 20, tick(), ids).attempt;
  A.update(state, cx, active.attempt_id, 'f1', { kind: 'single_choice', option_id: 'b' }, tick());
  if (cx.mode === 'project') P.updateProjectNotes(state, cx, { project_title: 'Drop tests', planning_notes: 'Plan' }, tick());
  return { cx, state, ids, now: tick(), active };
}

function exported(env) {
  return S.serialize(env.state, env.now);
}

function importText(env, text) {
  return ST.prepareImport(text, Buffer.byteLength(text, 'utf8'), env.cx);
}

test('a state with every kind of record round trips unchanged', () => {
  const env = richState();
  const text = exported(env);
  const r = importText(env, text);
  assert.equal(r.ok, true, r.detail);
  assert.deepEqual(JSON.parse(S.serialize(r.state)), JSON.parse(text));
  assert.deepEqual(r.summary, { attempts: env.state.task_attempts.length + 3 });
  // Grades are recomputed from the course, not stored.
  for (const a of r.state.assessment_attempts) {
    assert.deepEqual(app.grading.summarizeAttempt(env.cx, a), app.grading.summarizeAttempt(env.cx, env.state.assessment_attempts.find((x) => x.attempt_id === a.attempt_id)));
  }
  assert.ok(!text.includes('correct_option_id'));
  assert.ok(!text.includes('Solution for'));
  const again = importText(env, S.serialize(r.state));
  assert.equal(again.ok, true);
});

test('project notes are accepted in project mode', () => {
  const env = richState('project');
  const r = importText(env, exported(env));
  assert.equal(r.ok, true, r.detail);
  assert.equal(r.state.project_notes.project_title, 'Drop tests');
});

test('learner text that looks like code stays ordinary text', () => {
  const env = richState();
  const r = importText(env, exported(env));
  const open = r.state.task_attempts.find((a) => a.task_id === 't_open');
  assert.equal(open.answer.text, 'g is about 9.81 m/s2. ```code``` <b>bold</b> {"__proto__": 1}');
});

test('finishing an import reconciles overdue timed attempts with their original deadline', () => {
  const env = richState();
  const r = importText(env, exported(env));
  const later = env.active.deadline_ms + 60 * MIN;
  const done = ST.finishImport(r.state, later);
  assert.equal(done.expired.length, 1);
  const a = done.state.assessment_attempts.find((x) => x.attempt_id === env.active.attempt_id);
  assert.equal(a.status, 'expired');
  assert.equal(a.completed_at_ms, env.active.deadline_ms);
  assert.equal(S.validateState(JSON.parse(S.serialize(done.state, later)), env.cx).ok, true);
});

// Each case mutates the exported JSON object; the import must be rejected with the code.
const cases = [
  ['wrong course ID', (o) => { o.course_identity.course_id = 'other-course'; }, 'wrong_course'],
  ['wrong revision', (o) => { o.course_identity.course_revision = '4'; }, 'wrong_course'],
  ['wrong content hash', (o) => { o.course_identity.content_hash = 'f'.repeat(64); }, 'wrong_course'],
  ['wrong content schema version', (o) => { o.course_identity.schema_version = '2.0.0'; }, 'wrong_course'],
  ['unknown state schema version', (o) => { o.state_schema_version = '2.0.0'; }, 'unsupported_version'],
  ['missing state schema version', (o) => { delete o.state_schema_version; }, 'invalid'],
  ['unexpected root field', (o) => { o.extra = 1; }, 'invalid'],
  ['missing root field', (o) => { delete o.manual_review_notes; }, 'invalid'],
  ['unexpected attempt field', (o) => { o.task_attempts[0].grade = 'correct'; }, 'invalid'],
  ['unknown task', (o) => { o.task_attempts[0].task_id = 'ghost'; }, 'invalid'],
  ['task attempt on an exam task', (o) => { o.task_attempts[0].task_id = 'e1'; o.task_attempts[0].answer = { kind: 'single_choice', option_id: 'a' }; }, 'invalid'],
  ['mismatched answer kind', (o) => { o.task_attempts[0].answer = { kind: 'numeric', raw: '1' }; }, 'invalid'],
  ['unknown option', (o) => { o.task_attempts[0].answer.option_id = 'zz'; }, 'invalid'],
  ['duplicate multiple-choice options', (o) => { const a = o.task_attempts.find((x) => x.task_id === 't_mc'); a.answer.option_ids = ['a', 'a']; }, 'invalid'],
  ['answer over max_characters', (o) => { const a = o.task_attempts.find((x) => x.task_id === 't_open'); a.answer.text = 'x'.repeat(2001); }, 'invalid'],
  ['numeric raw over 200 characters', (o) => { const a = o.task_attempts.find((x) => x.task_id === 't_num'); a.answer.raw = '1'.repeat(201); }, 'invalid'],
  ['unknown observation field', (o) => { const a = o.task_attempts.find((x) => x.task_id === 't_prac'); a.answer.observations.smell = 'none'; }, 'invalid'],
  ['empty evidence reference', (o) => { const a = o.task_attempts.find((x) => x.task_id === 't_proj'); a.answer.evidence_references.push('  '); }, 'invalid'],
  ['hint index out of range', (o) => { const a = o.task_attempts.find((x) => x.task_id === 't_num'); a.support_used = [{ type: 'hint', index: 5 }]; }, 'invalid'],
  ['repeated support reference', (o) => { const a = o.task_attempts.find((x) => x.task_id === 't_num'); a.support_used = [{ type: 'solution' }, { type: 'solution' }]; }, 'invalid'],
  ['created after updated', (o) => { o.task_attempts[0].created_at_ms = o.task_attempts[0].updated_at_ms + 1; }, 'invalid'],
  ['draft that is not the last attempt', (o) => { o.task_attempts[0].status = 'draft'; }, 'invalid'],
  ['duplicate attempt IDs across arrays', (o) => { o.assessment_attempts[0].attempt_id = o.task_attempts[0].attempt_id; }, 'invalid'],
  ['invalid record ID', (o) => { o.task_attempts[0].attempt_id = 'a-XYZ'; }, 'invalid'],
  ['unknown assessment', (o) => { o.assessment_attempts[0].assessment_id = 'x9'; }, 'invalid'],
  ['reordered task sequence', (o) => { o.assessment_attempts[0].task_order = ['e2', 'e1', 'e3']; }, 'invalid'],
  ['shortened task sequence', (o) => { o.assessment_attempts[0].task_order = ['e1', 'e2']; delete o.assessment_attempts[0].answers.e3; }, 'invalid'],
  ['duplicated task in sequence', (o) => { o.assessment_attempts[0].task_order = ['e1', 'e1', 'e2', 'e3']; }, 'invalid'],
  ['answer for a task outside the attempt', (o) => { o.assessment_attempts[0].answers.t_sc = { kind: 'single_choice', option_id: 'a' }; }, 'invalid'],
  ['timed deadline mismatch', (o) => { o.assessment_attempts[0].deadline_ms += 1000; }, 'invalid'],
  ['timed attempt with support', (o) => { o.assessment_attempts[0].support_used = { e1: [{ type: 'solution' }] }; }, 'invalid'],
  ['submitted timed attempt ending at the deadline', (o) => { o.assessment_attempts[0].completed_at_ms = o.assessment_attempts[0].deadline_ms; }, 'invalid'],
  ['expired attempt not ending at the deadline', (o) => { const a = o.assessment_attempts[0]; a.status = 'expired'; a.completed_at_ms = a.deadline_ms - 1; }, 'invalid'],
  ['expired practice attempt', (o) => { o.assessment_attempts[1].status = 'expired'; }, 'invalid'],
  ['practice attempt with a deadline', (o) => { const a = o.assessment_attempts[1]; a.duration_seconds = 60; a.deadline_ms = a.started_at_ms + 60000; }, 'invalid'],
  ['practice attempt with timed timing status', (o) => { o.assessment_attempts[1].timing_status = 'normal'; }, 'invalid'],
  ['in-progress attempt with a completion time', (o) => { o.assessment_attempts[2].completed_at_ms = o.assessment_attempts[2].started_at_ms; }, 'invalid'],
  ['two in-progress attempts for one assessment', (o) => {
    const p = o.assessment_attempts[1];
    p.status = 'in_progress'; p.completed_at_ms = null;
    const q = JSON.parse(JSON.stringify(p)); q.attempt_id = 'a-' + 'e'.repeat(32);
    o.assessment_attempts.push(q);
  }, 'invalid'],
  ['multiple active timed attempts', (o) => {
    const a = o.assessment_attempts[0];
    a.status = 'in_progress'; a.completed_at_ms = null;
  }, 'invalid'],
  ['project notes outside project mode', (o) => { o.project_notes = { project_title: '', planning_notes: '', updated_at_ms: null }; }, 'invalid'],
  ['negative timestamp', (o) => { o.saved_at_ms = -1; }, 'invalid'],
  ['fractional timestamp', (o) => { o.task_attempts[0].updated_at_ms += 0.5; }, 'invalid'],
  ['string timestamp', (o) => { o.saved_at_ms = String(o.saved_at_ms); }, 'invalid'],
  ['array instead of object', (o) => { o.section_progress = []; }, 'invalid'],
  ['object instead of array', (o) => { o.manual_review_notes = {}; }, 'invalid']
];

for (const [name, mutate, code] of cases) {
  test('import rejects: ' + name, () => {
    const env = richState();
    const text = exported(env);
    const before = S.serialize(env.state);
    const obj = JSON.parse(text);
    mutate(obj);
    const r = importText(env, JSON.stringify(obj));
    assert.equal(r.ok, false, name);
    assert.equal(r.code, code, name + ': ' + r.detail);
    assert.equal(typeof r.detail, 'string');
    assert.equal(S.serialize(env.state), before, 'current state unchanged');
  });
}

// Text-level cases that JSON.stringify cannot express directly.
const textCases = [
  ['malformed JSON', (t) => t.slice(0, -2), 'not_json'],
  ['empty file', () => '', 'not_json'],
  ['JSON array', () => '[]', 'invalid'],
  ['__proto__ key in a map', (t) => t.replace('"section_progress":{}', '"section_progress":{"__proto__":"read"}'), 'invalid'],
  ['__proto__ key at the root', (t) => t.replace('{"state_schema_version"', '{"__proto__":{"polluted":true},"state_schema_version"'), 'invalid'],
  ['constructor key in an answer', (t) => t.replace('"kind":"single_choice"', '"constructor":{"prototype":1},"kind":"single_choice"'), 'invalid'],
  ['prototype key in observations', (t) => t.replace('"observations":{', '"observations":{"prototype":"x",'), 'invalid'],
  ['non-finite number', (t) => t.replace(/"saved_at_ms":\d+/, '"saved_at_ms":1e400'), 'invalid'],
  ['non-finite number in an attempt', (t) => t.replace(/"started_at_ms":\d+/, '"started_at_ms":-1e999'), 'invalid']
];

for (const [name, change, code] of textCases) {
  test('import rejects: ' + name, () => {
    const env = richState();
    const text = change(exported(env));
    const r = importText(env, text);
    assert.equal(r.ok, false, name);
    assert.equal(r.code, code, name + ': ' + r.detail);
    assert.equal(({}).polluted, undefined);
  });
}

test('import rejects oversized input before parsing', () => {
  const env = richState();
  const big = '{"pad":"' + 'a'.repeat(10 * 1024 * 1024) + '"}';
  assert.equal(importText(env, big).code, 'too_large');
  assert.equal(ST.prepareImport('{}', 10 * 1024 * 1024 + 1, env.cx).code, 'too_large');
  const ok = exported(env);
  assert.equal(ST.prepareImport(ok, 10 * 1024 * 1024, env.cx).ok, true);
});

test('records of features that no longer exist are dropped, so an old backup of the same guide still opens', () => {
  const env = richState();
  const old = JSON.parse(exported(env));
  old.section_progress = { s1: 'read' };
  old.teach_back_progress = { tb1: { status: 'partly_explained', checklist_revealed: true, note: 'My words', updated_at_ms: T0 } };
  old.review_sessions_completed = [{ review_session_id: 'rv1', completed_at_ms: T0 }];
  const r = importText(env, JSON.stringify(old));
  assert.equal(r.ok, true, r.detail);
  assert.deepEqual(JSON.parse(S.serialize(r.state)), JSON.parse(exported(env)));
});

test('validated states use null-prototype maps', () => {
  const env = richState();
  const r = importText(env, exported(env));
  assert.equal(Object.getPrototypeOf(r.state.section_progress), null);
  assert.equal(Object.getPrototypeOf(r.state.teach_back_progress), null);
  assert.equal(Object.getPrototypeOf(r.state.assessment_attempts[0].answers), null);
  const prac = r.state.task_attempts.find((a) => a.task_id === 't_prac');
  assert.equal(Object.getPrototypeOf(prac.answer.observations), null);
});

test('the empty state is valid and identity comes from the manifest', () => {
  const cx = makeContext();
  const s = S.emptyState(cx, T0);
  assert.equal(s.course_identity.content_hash, HASH);
  assert.equal(S.validateState(JSON.parse(S.serialize(s, T0)), cx).ok, true);
  assert.equal(S.validateState(clone({ a: 1 }), cx).ok, false);
});

test('observation fields with reserved names get no state key, so saved progress stays loadable', () => {
  // The content schema allows these names; the state import rejects them as keys.
  const course = makeCourse();
  const prac = course.tasks.find((x) => x.id === 't_prac');
  prac.answer_spec.observation_fields = ['__proto__', 'constructor', 'temperature'];
  const cx = S.createContext(course, makeManifest(course));
  assert.deepEqual(Object.keys(S.emptyAnswer(cx.tasks.t_prac).observations), ['temperature']);
  const state = S.emptyState(cx, T0);
  const ids = idGen();
  const reserved = { kind: 'practical_evidence', text: 'Measured', observations: JSON.parse('{"__proto__": "21 C"}') };
  assert.equal(TK.setAnswer(state, cx, 't_prac', reserved, T0 + 1000, ids).ok, false);
  const fine = { kind: 'practical_evidence', text: 'Measured', observations: { temperature: '21 C' } };
  assert.equal(TK.setAnswer(state, cx, 't_prac', fine, T0 + 2000, ids).ok, true);
  const text = S.serialize(state, T0 + 3000);
  const back = S.parseState(text, cx);
  assert.equal(back.ok, true, back.detail);
  assert.equal(back.state.task_attempts[0].answer.observations.temperature, '21 C');
});
