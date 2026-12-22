'use strict';
// Saving: the status line only claims what is true, a backup moves the work to another browser, and a file
// that does not fit changes nothing.

const test = require('node:test');
const assert = require('node:assert/strict');
const { guide, open, task, button, result, answer, stored, waitStored, download } = require('./helpers');

const status = (page) => page.locator('[id="_s.status"]').textContent();
const ANSWER = 'Two resistors in parallel.';

async function work(page, g) {
  await answer(page, 'task-ohm-mc1', '0.3');
  await button(task(page, 'task-ohm-mc1'), g.L('check_answer')).click();
  await answer(page, 'task-design-app', ANSWER);
  await waitStored(page, (s) => s.task_attempts.length === 2);
}

async function importText(page, text) {
  await page.locator('[id="_bk.file"]').setInputFiles({ name: 'backup.json', mimeType: 'application/json', buffer: Buffer.from(text) });
}

test('work is saved in the browser and is there after a reload', async (t) => {
  const g = guide('exam-en');
  const page = await open(t, g);
  assert.equal(await status(page), g.L('storage_not_saved_yet'));
  await work(page, g);
  await page.locator('[id="_s.status"]', { hasText: g.L('storage_saved') }).waitFor();
  await page.reload();
  assert.equal(await result(page, 'task-ohm-mc1'), 'correct');
  assert.equal(await task(page, 'task-design-app').locator('textarea').inputValue(), ANSWER);
});

test('a backup restores the work in another browser, after a question', async (t) => {
  const g = guide('exam-en');
  const page = await open(t, g);
  await work(page, g);
  const backup = await download(page, () => button(page, g.L('save_backup')).click());
  assert.match(backup.name, /^study-dc-circuits-exam-r\d+-[0-9a-f]{8}-\d{4}-\d\d-\d\d\.json$/);

  const other = await open(t, g);
  await importText(other, backup.text);
  await button(other, g.L('cancel')).click();
  assert.equal(await stored(other), null, 'nothing changes without a yes');
  await importText(other, backup.text);
  await button(other, g.L('replace_progress')).click();
  assert.equal(await result(other, 'task-ohm-mc1'), 'correct');
  assert.equal(await task(other, 'task-design-app').locator('textarea').inputValue(), ANSWER);
});

test('a file that is damaged or belongs to another guide is refused and changes nothing', async (t) => {
  const g = guide('exam-en');
  const page = await open(t, g);
  await work(page, g);
  const backup = JSON.parse((await download(page, () => button(page, g.L('save_backup')).click())).text);
  const before = await stored(page);
  const wrongCourse = structuredClone(backup);
  wrongCourse.course_identity.course_id = 'another-course';
  const damaged = structuredClone(backup);
  damaged.task_attempts[0].grade = 'correct';
  for (const [text, reason] of [
    ['{"not": "finished"', g.L('import_reason_not_json')],
    [JSON.stringify(wrongCourse), g.L('import_reason_wrong_course')],
    [JSON.stringify(damaged), 'task_attempts/0']
  ]) {
    await importText(page, text);
    await page.locator('.backup-panel .msg', { hasText: reason }).waitFor();
    assert.equal(await page.getByRole('button', { name: g.L('replace_progress') }).count(), 0);
  }
  assert.deepEqual(await stored(page), before);
});

test('when the browser blocks storage the guide works and says that nothing is saved', async (t) => {
  const g = guide('exam-en');
  const page = await open(t, g, {
    init: () => Object.defineProperty(window, 'localStorage', { get() { throw new DOMException('blocked', 'SecurityError'); } })
  });
  await answer(page, 'task-ohm-mc1', '0.3');
  await button(task(page, 'task-ohm-mc1'), g.L('check_answer')).click();
  assert.equal(await result(page, 'task-ohm-mc1'), 'correct');
  assert.equal(await status(page), g.L('storage_unavailable'));
  const backup = await download(page, () => button(page, g.L('save_backup')).click());
  assert.equal(JSON.parse(backup.text).task_attempts.length, 1, 'a backup still works');
});

test('when saving starts to fail the status says so', async (t) => {
  const g = guide('exam-en');
  const page = await open(t, g);
  await work(page, g);
  await page.evaluate(() => {
    Storage.prototype.setItem = () => { throw new DOMException('full', 'QuotaExceededError'); };
  });
  await answer(page, 'task-design-app', 'A later version');
  await page.locator('[id="_s.status"]', { hasText: g.L('storage_write_failed') }).waitFor();
});

test('two open tabs never overwrite each other silently', async (t) => {
  const g = guide('exam-en');
  const first = await open(t, g);
  await answer(first, 'task-design-app', 'From the first tab');
  await waitStored(first, (s) => s.task_attempts.length === 1);
  const second = await open(t, g, { context: first.context() });
  await answer(second, 'task-design-app', 'From the second tab');
  await waitStored(second, (s) => s.task_attempts[0].answer.text === 'From the second tab');
  await first.locator('[id="_s.status"]', { hasText: g.L('storage_conflict') }).waitFor();
  await answer(first, 'task-design-app', 'Still the first tab');
  await first.waitForTimeout(1000);
  assert.equal((await stored(first)).task_attempts[0].answer.text, 'From the second tab');
  await button(first, g.L('storage_conflict_keep')).click();
  await waitStored(first, (s) => s.task_attempts[0].answer.text === 'Still the first tab');
});
