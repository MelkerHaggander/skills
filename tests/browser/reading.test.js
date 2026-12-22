'use strict';
// The page itself: it works offline, fits every screen, can be read without JavaScript and prints without answers.

const test = require('node:test');
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const { COURSES, FIXTURES, OUT, guide, buildCourse, open, task, answer, button } = require('./helpers');

// Structural problems of the open page: horizontal scrolling, skipped heading levels, repeated IDs, controls
// without a name and links to nowhere.
function structuralProblems() {
  const found = [];
  const root = document.documentElement;
  if (root.scrollWidth > root.clientWidth) found.push(`the page scrolls sideways (${root.scrollWidth} > ${root.clientWidth})`);
  let last = 0;
  for (const h of document.querySelectorAll('h1,h2,h3,h4,h5,h6')) {
    const level = Number(h.tagName[1]);
    if (level > last + 1) found.push(`heading level ${last} is followed by ${level}: ${h.textContent}`);
    last = level;
  }
  const ids = new Set();
  for (const el of document.querySelectorAll('[id]')) {
    if (ids.has(el.id)) found.push('repeated id ' + el.id);
    ids.add(el.id);
  }
  for (const el of document.querySelectorAll('input,textarea,select')) {
    if (!el.labels.length && !el.getAttribute('aria-label')) found.push('no label: ' + el.id);
  }
  for (const el of document.querySelectorAll('button')) {
    if (!el.textContent.trim() && !el.getAttribute('aria-label')) found.push('a button without a name');
  }
  for (const a of document.querySelectorAll('a[href^="#"]')) {
    if (!document.getElementById(decodeURIComponent(a.hash.slice(1)))) found.push('link to nowhere: ' + a.hash);
  }
  for (const el of document.querySelectorAll('table,pre')) {
    const region = el.closest('[role="region"]');
    if (!region || !region.hasAttribute('tabindex') || !region.getAttribute('aria-label')) found.push('wide content outside a scroll region');
  }
  return found;
}

// Opens every fold: hints, solutions, the source list and the parts of the contents list.
function openEverything() {
  document.querySelectorAll('details').forEach((d) => { d.open = true; });
  document.querySelectorAll('.reveal-toggle[aria-expanded="false"],.toc-expand[aria-expanded="false"]').forEach((b) => b.click());
}

// Visible text whose contrast against its background is below WCAG AA.
function lowContrast() {
  const parse = (s) => (s.match(/[\d.]+/g) || []).map(Number);
  const luminance = ([r, g, b]) => [r, g, b].map((v) => v / 255)
    .map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
    .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
  const background = (el) => {
    for (let e = el; e; e = e.parentElement) {
      const c = parse(getComputedStyle(e).backgroundColor);
      if (c.length === 3 || c[3] === 1) return c.slice(0, 3);
    }
    return [255, 255, 255];
  };
  const found = new Set();
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const el = walker.currentNode.parentElement;
    if (!walker.currentNode.nodeValue.trim() || !el.getClientRects().length || el.closest('svg,[disabled]')) continue;
    const style = getComputedStyle(el);
    if (style.visibility === 'hidden') continue;
    const [a, b] = [luminance(parse(style.color)), luminance(background(el))].sort((x, y) => y - x);
    const size = parseFloat(style.fontSize);
    const large = size >= 24 || (size >= 18.66 && Number(style.fontWeight) >= 700);
    const ratio = (a + 0.05) / (b + 0.05);
    if (ratio < (large ? 3 : 4.5)) found.add(`${ratio.toFixed(2)} ${el.tagName}.${el.className}: ${walker.currentNode.nodeValue.trim().slice(0, 40)}`);
  }
  return [...found];
}

for (const name of Object.keys(COURSES)) {
  test(`${name}: opens offline, fits phones and desktops, and has a sound structure`, async (t) => {
    const page = await open(t, guide(name));
    await page.evaluate(openEverything);
    for (const width of [320, 390, 768, 1280]) {
      await page.setViewportSize({ width, height: 900 });
      assert.deepEqual(await page.evaluate(structuralProblems), [], width + ' px');
    }
  });
}

for (const dark of [false, true]) {
  test(`text has enough contrast in ${dark ? 'dark' : 'light'} mode`, async (t) => {
    const g = guide('exam-en');
    const page = await open(t, g, { dark });
    await answer(page, 'task-ohm-mc1', '5');
    await button(task(page, 'task-ohm-mc1'), g.L('check_answer')).click();
    await page.evaluate(openEverything);
    assert.deepEqual(await page.evaluate(lowContrast), []);
  });
}

test('the contents list folds, follows its links and opens on a phone', async (t) => {
  const g = guide('exam-en');
  const page = await open(t, g);
  const link = page.locator('.toc a[href="#th-parallel"]');
  assert.equal(await link.isVisible(), false, 'the parts of a module start folded');
  const expand = page.locator('.toc li', { has: page.locator('> a[href="#mod-networks"]') }).locator('> button');
  await expand.click();
  assert.equal(await expand.getAttribute('aria-expanded'), 'true');
  await link.click();
  await page.waitForFunction(() => Math.abs(document.getElementById('th-parallel').getBoundingClientRect().top) < 200);

  const phone = await open(t, g, { viewport: { width: 390, height: 844 } });
  const list = phone.locator('.toc-list');
  assert.equal(await list.isVisible(), false);
  await button(phone, g.L('show_contents')).click();
  assert.equal(await list.isVisible(), true);
});

test('without JavaScript the theory, the questions and the answers can still be read', async (t) => {
  const g = guide('exam-en');
  const page = await open(t, g, { noScript: true });
  assert.equal(await page.locator('[id="_s.nojs"]').isVisible(), true, 'a note explains what needs JavaScript');
  assert.equal(await page.locator('#th-ohm').isVisible(), true);
  assert.equal(await task(page, 'task-ohm-exam1').isVisible(), true);
  const solution = page.locator('[id="_sol.task-ohm-mc1"]');
  assert.equal(await solution.isVisible(), false);
  await task(page, 'task-ohm-mc1').locator('details[data-reveal-kind="solution"] > summary').click();
  assert.equal(await solution.isVisible(), true);
});

test('hints and solutions print only when the learner asks for them', async (t) => {
  const g = guide('exam-en');
  const page = await open(t, g);
  await page.emulateMedia({ media: 'print' });
  const visible = () => page.evaluate(() => ({
    answers: [...document.querySelectorAll('[data-answer-bearing] .reveal-body')].filter((e) => e.getClientRects().length).length,
    prompts: [...document.querySelectorAll('article.task')].filter((e) => e.getClientRects().length).length,
    controls: [...document.querySelectorAll('.toc,.task-actions,.statusbar,.feedback')].filter((e) => e.getClientRects().length).length
  }));
  assert.deepEqual(await visible(), { answers: 0, prompts: g.course.tasks.length, controls: 0 });
  await page.emulateMedia({ media: 'screen' });
  await page.getByLabel(g.L('print_include_solutions')).check();
  await page.emulateMedia({ media: 'print' });
  const shown = await visible();
  assert.equal(shown.answers, await page.locator('[data-answer-bearing] .reveal-body').count());
  assert.equal(shown.controls, 0);
});

test('a course with 12 modules and 264 tasks is ready within five seconds', async (t) => {
  const source = path.join(OUT, 'large.json');
  execFileSync('python3', [path.join(FIXTURES, 'large_course.py'), source], { stdio: 'pipe' });
  const g = buildCourse(JSON.parse(fs.readFileSync(source, 'utf8')), 'large');
  const started = Date.now();
  const page = await open(t, g);
  await button(task(page, 't-12-app-01'), g.L('check_answer')).waitFor();
  assert.ok(Date.now() - started < 5000, `${Date.now() - started} ms`);
});
