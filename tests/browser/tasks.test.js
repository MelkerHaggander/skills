'use strict';
// Untimed tasks: answers are checked in the page, help stays closed until it is opened, and work is saved.

const test = require('node:test');
const assert = require('node:assert/strict');
const { guide, open, task, button, result, answer, waitStored } = require('./helpers');

const CHECKED = [
  ['task-ohm-mc1', '0.3', 'correct'],
  ['task-ohm-app1', '2 000', 'invalid'],
  ['task-series-app', '6,0', 'correct'],
  ['task-series-mc', '640', 'incorrect'],
  ['task-measure-mc', 'opt-series', 'correct'],
  ['task-parallel-mc', 'opt-9', 'incorrect'],
  ['task-power-mc', ['opt-vi', 'opt-i2r', 'opt-v2r'], 'correct']
];

test('choice and number questions are checked at once', async (t) => {
  const g = guide('exam-en');
  const page = await open(t, g);
  for (const [id, value, expected] of CHECKED) {
    await answer(page, id, value);
    await button(task(page, id), g.L('check_answer')).click();
    assert.equal(await result(page, id), expected, id);
  }
  // Every answer that was checked counts as finished work, right, wrong or not a number.
  await page.locator('[data-progress="tasks"]', { hasText: g.L('progress_tasks', { done: 7, total: 16 }) }).waitFor();
});

test('a retry keeps the earlier attempt and starts empty', async (t) => {
  const g = guide('exam-en');
  const page = await open(t, g);
  const box = task(page, 'task-ohm-mc1');
  await answer(page, 'task-ohm-mc1', '5');
  await button(box, g.L('check_answer')).click();
  await button(box, g.L('retry')).click();
  assert.equal(await box.locator('input.numeric-input').inputValue(), '');
  await answer(page, 'task-ohm-mc1', '0,3');
  await button(box, g.L('check_answer')).click();
  assert.equal(await result(page, 'task-ohm-mc1'), 'correct');
  const state = await waitStored(page, (s) => s.task_attempts.length === 2);
  assert.deepEqual(state.task_attempts.map((a) => [a.status, a.answer.raw]), [['finalized', '5'], ['finalized', '0,3']]);
});

test('hints and the solution are closed until opened, and the result names the help that was used', async (t) => {
  const g = guide('exam-en');
  const page = await open(t, g);
  const box = task(page, 'task-ohm-app1');
  assert.equal(await box.locator('.reveal-body:visible').count(), 0);
  await box.locator('.reveal[data-reveal-kind="hint"][data-index="1"] .reveal-toggle').click();
  assert.equal(await box.locator('.reveal-body:visible').count(), 1);
  await answer(page, 'task-ohm-app1', '2000');
  await button(box, g.L('check_answer')).click();
  assert.ok((await box.locator('.attempt-line').textContent()).includes(g.L('support_hint_n', { n: 2 })));
});

test('an open answer is written, saved and compared with the solution, without a hand-in', async (t) => {
  const g = guide('exam-en');
  const page = await open(t, g);
  const box = task(page, 'task-design-app');
  assert.equal(await box.locator('.task-controls button').count(), 0);
  await answer(page, 'task-design-app', 'Two resistors in parallel, because the current divides.');
  await waitStored(page, (s) => s.task_attempts.some((a) => a.answer.text.startsWith('Two resistors')));
  await box.locator('.reveal[data-reveal-kind="rubric"] .reveal-toggle').click();
  assert.equal(await box.locator('.rubric table').isVisible(), true);
  await page.reload();
  assert.equal(await box.locator('textarea').inputValue(), 'Two resistors in parallel, because the current divides.');
});

test('a project guide keeps the plan and the milestone work', async (t) => {
  const g = guide('project-en');
  const page = await open(t, g);
  await page.getByLabel(g.L('project_title')).fill('Bench light');
  await answer(page, 'task-ms-plan', 'Plan: one LED and one resistor.');
  await waitStored(page, (s) => s.project_notes && s.project_notes.project_title === 'Bench light' && s.task_attempts.length === 1);
  await page.reload();
  assert.equal(await page.getByLabel(g.L('project_title')).inputValue(), 'Bench light');
  assert.equal(await task(page, 'task-ms-plan').locator('textarea').first().inputValue(), 'Plan: one LED and one resistor.');
});

test('a Swedish guide speaks Swedish and reads a decimal comma', async (t) => {
  const g = guide('slice-sv');
  const page = await open(t, g);
  assert.equal(await page.locator('html').getAttribute('lang'), 'sv');
  await answer(page, 'task-kontroll-strom', '3,0');
  await button(task(page, 'task-kontroll-strom'), 'Rätta svaret').click();
  assert.equal(await task(page, 'task-kontroll-strom').locator('.result-text').textContent(), g.L('result_correct'));
});
