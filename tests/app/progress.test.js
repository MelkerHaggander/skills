'use strict';
// Progress: which tasks count as finished, and how the panel groups them.

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const { app, makeCourse, makeManifest, idGen, clone, T0 } = require('./helpers');

const ROOT = path.join(__dirname, '..', '..');

const S = app.state;
const A = app.attempts;
const P = app.progress;
const TK = app.tasks;

// A copy of the helper course's single-choice task t_sc with another ID and role.
function taskLike(course, id, role) {
  return Object.assign(clone(course.tasks.find((t) => t.id === 't_sc')), { id, role });
}

// The helper course with one recall task.
function withRecall(mode) {
  const course = makeCourse(mode);
  course.tasks.push(taskLike(course, 't_recall', 'review'));
  course.modules[0].recall_task_ids = ['t_recall'];
  return course;
}

test('the progress lines count finished tasks, with recall tasks on a line of their own', () => {
  const course = withRecall();
  const cx = S.createContext(course, makeManifest(course));
  const state = S.emptyState(cx, T0);
  const main = cx.taskOrder.length - 1; // exam questions included
  assert.deepEqual(P.groups(cx), { main: cx.taskOrder.filter((id) => id !== 't_recall'), review: ['t_recall'] });
  const ids = idGen();
  let t = T0;
  const counts = () => {
    const s = P.summary(state, cx);
    return [s.tasks_done, s.tasks_total, s.review_done, s.review_total];
  };
  const choose = (id, option) => TK.setAnswer(state, cx, id, { kind: 'single_choice', option_id: option }, (t += 10), ids);
  assert.deepEqual(counts(), [0, main, 0, 1]);
  choose('t_recall', 'b');
  assert.deepEqual(counts(), [0, main, 0, 1], 'an answer that is not checked does not count');
  TK.finalize(state, cx, 't_recall', (t += 1));
  assert.deepEqual(counts(), [0, main, 1, 1]);
  choose('t_sc', 'b');
  TK.finalize(state, cx, 't_sc', (t += 1));
  assert.deepEqual(counts(), [1, main, 1, 1]);
  choose('t_recall', 'a');
  assert.deepEqual(counts(), [1, main, 1, 1], 'a new try leaves the task finished');
  TK.setAnswer(state, cx, 't_open', { kind: 'open_response', text: ' ' }, (t += 10), ids);
  assert.deepEqual(counts(), [1, main, 1, 1], 'a blank open answer does not count');
  TK.setAnswer(state, cx, 't_open', { kind: 'open_response', text: 'Written.' }, (t += 10), ids);
  assert.deepEqual(counts(), [2, main, 1, 1], 'a written open answer counts without a hand-in');
});

test('exam questions count once the attempt has ended', () => {
  const course = makeCourse();
  const cx = S.createContext(course, makeManifest(course));
  const state = S.emptyState(cx, T0);
  const a = A.start(state, cx, 'x1', 'timed', 30, T0, idGen()).attempt;
  A.update(state, cx, a.attempt_id, 'e1', { kind: 'single_choice', option_id: 'b' }, T0 + 1);
  assert.equal(P.summary(state, cx).tasks_done, 0);
  A.submit(state, cx, a.attempt_id, T0 + 2);
  assert.equal(P.summary(state, cx).tasks_done, 1, 'only the answered question counts');
});

// Each course's task labels as placement.py gives them: { name: { task_id: label key } }.
function placementLabels(courses) {
  const py = [
    'import json, sys',
    'sys.dont_write_bytecode = True',
    'sys.path.insert(0, sys.argv[1])',
    'from studykit import placement',
    'courses = json.load(sys.stdin)',
    'print(json.dumps({name: {tid: key for tid, (key, n) in placement.compute(c).labels.items()} for name, c in courses.items()}))',
  ].join('\n');
  const out = execFileSync('python3', ['-I', '-c', py, path.join(ROOT, 'study', 'scripts')], { input: JSON.stringify(courses), encoding: 'utf8' });
  return JSON.parse(out);
}

// The groups that the labels give: task_review, and every other label (or none).
function groupsByLabel(course, labelOf) {
  const want = { main: [], review: [] };
  course.tasks.forEach((t) => (labelOf[t.id] === 'task_review' ? want.review : want.main).push(t.id));
  return want;
}

test('the home of a task decides its progress line, not its role', () => {
  const course = makeCourse();
  const add = (id, role) => course.tasks.push(taskLike(course, id, role));
  const m = course.modules[0];
  // Labelled "Review task n" whatever the role: a recall block takes the roles review, microcheck and application.
  add('t_recall_app', 'application');
  add('t_recall_mc', 'microcheck');
  m.recall_task_ids = ['t_recall_app', 't_recall_mc'];
  // Labelled "Check n" (warning semantic.role_slot_mismatch): a review task listed as a check.
  add('t_check_review', 'review');
  m.theory_sections[1].microcheck_task_ids = ['t_check_review'];
  // Unplaced (an error that the validator reports): no label, so the main line.
  add('t_nowhere', 'review');
  const cx = S.createContext(course, makeManifest(course));
  const groups = P.groups(cx);
  assert.deepEqual(groups.review, ['t_recall_app', 't_recall_mc']);
  for (const id of ['t_check_review', 't_nowhere', 't_sc', 'e1', 'f1']) assert.ok(groups.main.includes(id), id);
  // The same groups as the labels of placement.py, which the guide's headings show.
  assert.deepEqual(groups, groupsByLabel(course, placementLabels({ course }).course));
});

test('a task listed in the project brief keeps its milestone or project task label, so it stays on the main line', () => {
  const course = makeCourse('project');
  course.tasks.push(taskLike(course, 't_sup', 'application'));
  // Both are also in the recall block, whose home label is "Review task n", but the brief's labels win.
  course.modules[0].recall_task_ids = ['t_proj', 't_sup'];
  course.project_brief = { title: 'Brief', summary_md: 'Build it.', milestone_task_ids: ['t_proj'], supplemental_task_ids: ['t_sup'] };
  const cx = S.createContext(course, makeManifest(course));
  const groups = P.groups(cx);
  assert.deepEqual(groups.review, []);
  assert.deepEqual(groups, groupsByLabel(course, placementLabels({ course }).course));
});

test('the progress groups match the labels of placement.py for every test course', () => {
  const files = ['exam-en', 'project-en', 'slice-sv'].map((n) => path.join(ROOT, 'tests', 'fixtures', n + '.json'));
  files.push(path.join(ROOT, 'study', 'assets', 'example-course.json'));
  const courses = {};
  files.forEach((f) => {
    courses[path.relative(ROOT, f)] = JSON.parse(fs.readFileSync(f, 'utf8'));
  });
  const labels = placementLabels(courses);
  let recallTasks = 0;
  for (const name of Object.keys(courses)) {
    const cx = S.createContext(courses[name], makeManifest(courses[name]));
    const groups = P.groups(cx);
    assert.deepEqual(groups, groupsByLabel(courses[name], labels[name]), name);
    recallTasks += groups.review.length;
  }
  assert.ok(recallTasks > 0, 'the courses have recall tasks');
});
