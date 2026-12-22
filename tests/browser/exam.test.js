'use strict';
// Exams: questions stay hidden until the learner starts, a timed attempt has one fixed deadline and no help,
// and an ended attempt shows its results. Time is controlled with a fake clock.

const test = require('node:test');
const assert = require('node:assert/strict');
const { guide, open, task, exam, button, answer, stored, waitStored } = require('./helpers');

const T0 = Date.UTC(2026, 0, 15, 9, 0, 0);
const MINUTE = 60000;
const ID = 'exam-mod-ohm'; // 15 minutes: one choice question and one open question

// The app saves typed text after a short pause; the clock stands still unless a test moves it.
const settle = (page) => page.clock.runFor(1000);
const attempts = async (page) => ((await stored(page)) || { assessment_attempts: [] }).assessment_attempts;
const start = (page, g, label = 'start_exam', id = ID) => button(exam(page, id), g.L(label)).click();
const submit = (page, g, id = ID) => button(exam(page, id), g.L('submit')).click();
const visibleHelp = (page) => exam(page, ID).locator('.reveal-toggle:visible').count();

test('the questions are hidden until the exam starts, and there is no help during a timed exam', async (t) => {
  const g = guide('exam-en');
  const page = await open(t, g, { clock: T0 });
  const question = task(page, 'task-ohm-exam1');
  assert.equal(await question.isVisible(), false);
  await start(page, g);
  assert.equal(await question.isVisible(), true);
  assert.equal(await visibleHelp(page), 0, 'no hint, rubric or solution');
  assert.equal(await page.locator('.timerbar-time').textContent(), g.L('time_remaining', { time: '15:00' }));
  await page.clock.runFor(5 * MINUTE + 1000);
  assert.match(await page.locator('.timerbar-time').textContent(), /(10:00|9:59)$/);
});

test('submitting ends the exam and shows the result, the answers and the solutions', async (t) => {
  const g = guide('exam-en');
  const page = await open(t, g, { clock: T0 });
  await start(page, g);
  await answer(page, 'task-ohm-exam1', 'opt-c');
  await answer(page, 'task-ohm-exam2', 'The resistance limits the current.');
  await settle(page);
  await submit(page, g);
  const results = exam(page, ID).locator('.results-summary');
  assert.equal(await results.locator('.subtotal').textContent(), g.L('objective_subtotal', { correct: 1, total: 1 }));
  assert.equal(await results.getByText(g.L('open_answers_count', { n: 1 }), { exact: true }).count(), 1);
  assert.equal(await results.locator('li[data-result="correct"]').count(), 1);
  assert.ok(await visibleHelp(page) > 0, 'the solutions can be opened');
  assert.deepEqual((await attempts(page)).map((a) => a.status), ['submitted']);
});

test('the exam ends by itself at the deadline and keeps the answers written before it', async (t) => {
  const g = guide('exam-en');
  const page = await open(t, g, { clock: T0 });
  await start(page, g);
  await answer(page, 'task-ohm-exam1', 'opt-c');
  await page.clock.runFor(15 * MINUTE + 1000);
  const [a] = await attempts(page);
  assert.deepEqual([a.status, a.completed_at_ms - a.started_at_ms], ['expired', 15 * MINUTE]);
  assert.equal(a.answers['task-ohm-exam1'].option_id, 'opt-c');
  assert.equal(await exam(page, ID).locator('.subtotal').textContent(), g.L('objective_subtotal', { correct: 1, total: 1 }));
});

test('reloading keeps the answers and the deadline, and a closed page does not stop the clock', async (t) => {
  const g = guide('exam-en');
  const page = await open(t, g, { clock: T0 });
  await start(page, g);
  await answer(page, 'task-ohm-exam2', 'Half an answer');
  await settle(page);
  const [before] = await attempts(page);
  await page.reload();
  assert.equal(await task(page, 'task-ohm-exam2').locator('textarea').inputValue(), 'Half an answer');
  assert.equal((await attempts(page))[0].deadline_ms, before.deadline_ms);
  await page.clock.setSystemTime(before.deadline_ms + MINUTE);
  await page.reload();
  const [after] = await attempts(page);
  assert.deepEqual([after.status, after.completed_at_ms], ['expired', before.deadline_ms]);
  assert.equal(after.answers['task-ohm-exam2'].text, 'Half an answer');
});

test('a practice attempt has no time limit and shows help', async (t) => {
  const g = guide('exam-en');
  const page = await open(t, g, { clock: T0 });
  await start(page, g, 'start_practice');
  assert.equal(await page.locator('[id="_s.timerbar"]').isVisible(), false);
  assert.ok(await visibleHelp(page) > 0);
  await page.clock.runFor(60 * MINUTE);
  assert.deepEqual((await attempts(page)).map((a) => [a.mode, a.status]), [['practice', 'in_progress']]);
});

test('a retake is a new attempt, and the earlier one stays in the history', async (t) => {
  const g = guide('exam-en');
  const page = await open(t, g, { clock: T0 });
  await start(page, g);
  await answer(page, 'task-ohm-exam1', 'opt-a');
  await submit(page, g);
  await start(page, g, 'retake_timed');
  assert.equal(await task(page, 'task-ohm-exam1').locator('input:checked').count(), 0, 'the new attempt starts empty');
  await answer(page, 'task-ohm-exam1', 'opt-c');
  await submit(page, g);
  const history = exam(page, ID).locator('.history-list > li');
  assert.equal(await history.count(), 2);
  assert.ok((await history.first().textContent()).includes(g.L('objective_subtotal', { correct: 1, total: 1 })), 'the newest first');
  assert.ok((await history.last().textContent()).includes(g.L('objective_subtotal', { correct: 0, total: 1 })));
});

test('one timed exam at a time, with a length the learner may change', async (t) => {
  const g = guide('exam-en');
  const page = await open(t, g, { clock: T0 });
  const length = exam(page, ID).getByLabel(g.L('duration_minutes'));
  await length.fill('0');
  await start(page, g);
  assert.deepEqual(await attempts(page), [], 'zero minutes is refused');
  await length.fill('20');
  await start(page, g);
  assert.equal((await attempts(page))[0].duration_seconds, 20 * 60);
  assert.equal(await button(exam(page, 'exam-final'), g.L('start_exam')).isEnabled(), false);
});

test('an abandoned exam asks first and stays in the history', async (t) => {
  const g = guide('exam-en');
  const page = await open(t, g, { clock: T0 });
  await start(page, g);
  await button(exam(page, ID), g.L('abandon_attempt')).click();
  assert.deepEqual((await attempts(page)).map((a) => a.status), ['in_progress']);
  await button(exam(page, ID), g.L('confirm')).click();
  await waitStored(page, (s) => s.assessment_attempts[0].status === 'abandoned');
});
