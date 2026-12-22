'use strict';
// Interface texts: saving messages claim only what is known, and counts read correctly for one.
// The browser parts are in tests/browser/ui-labels.test.js.

const test = require('node:test');
const assert = require('node:assert/strict');
const { app, registry, makeContext, idGen, labels, fakeBackend, T0 } = require('./helpers');

const S = app.state;
const TK = app.tasks;
const ST = app.storage;
const LANGS = Object.keys(registry.baseline);

// Words that say the work was saved (en, sv). Status texts that state a real write may use them.
const SAVED = /\bsaved\b|\bsparad|\bsparat|\bsparats\b/i;

test('messages shown after a write whose result is not known never claim a save', () => {
  for (const lang of LANGS) {
    const L = labels(lang);
    for (const k of ['assessment_recorded', 'attempt_expired_while_closed', 'announce_expired', 'backup_created']) {
      assert.ok(!SAVED.test(L(k, { name: 'f.json' })), lang + ':' + k + ': ' + L(k));
    }
  }
});

test('the corrupt-storage status says new work is not saved and where to fix it', () => {
  for (const lang of LANGS) {
    const L = labels(lang);
    const status = ST.statusText(L, { code: 'corrupt', time: null });
    assert.equal(status, L('storage_corrupt'));
    // The fix is named by the section heading the learner sees (Saving status), in both messages.
    assert.ok(status.includes(L('storage_status')), lang);
    assert.ok(ST.statusText(L, { code: 'conflict', time: null }).includes(L('storage_status')), lang);
  }
  const en = labels('en');
  assert.match(en('storage_corrupt'), /is not saved in this browser until you export or delete/);
  assert.match(en('storage_corrupt_export'), /resume saving/);
});

test('a corrupt stored value refuses every write until it is exported or discarded', () => {
  const backend = fakeBackend();
  const key = 'study:1:physics-basics:x';
  backend.data.set(key, '{not json');
  const store = ST.createStore(backend, key, () => T0);
  store.probe();
  store.setCorrupt(backend.getItem(key));
  const persist = ST.createPersistence(store, () => T0);
  persist.refresh();
  persist.markDirty();
  const r = persist.save('{"new":1}', false);
  assert.deepEqual([r.ok, r.reason, persist.status.code], [false, 'corrupt', 'corrupt']);
  assert.equal(backend.data.get(key), '{not json', 'the unreadable text is kept');
  store.releaseCorrupt();
  assert.equal(persist.save('{"new":1}', false).ok, true, 'after the export the write goes through');
  assert.equal(backend.data.get(key), '{"new":1}');
  assert.equal(persist.status.code, 'saved_at');
});

test('the import summary names the saved time and the number of attempts', () => {
  const cx = makeContext();
  const ids = idGen();
  const state = S.emptyState(cx, T0);
  TK.setAnswer(state, cx, 't_open', { kind: 'open_response', text: 'An answer' }, T0 + 1, ids);
  TK.setAnswer(state, cx, 't_sc', { kind: 'single_choice', option_id: 'a' }, T0 + 2, ids);
  assert.deepEqual(S.countSummary(state), { attempts: 2 });
  for (const lang of LANGS) {
    const text = labels(lang)('import_summary', Object.assign({ time: '2026-01-15 10:00' }, S.countSummary(state)));
    assert.ok(text.includes('2026-01-15 10:00') && /\b2\b/.test(text) && !/[{}]/.test(text), text);
  }
});

test('counts read correctly for 1 in both languages', () => {
  const one = { n: 1, attempts: 1, sections: 1, notes: 1, time: 'T', correct: 1, total: 1 };
  const bad = {
    en: /\b1 (points|minutes|attempts|sections|recorded assessments)\b/,
    sv: /\b1 (minuter|avslutade|sparade|försök,)|\bav 1 besvarade\b/,
  };
  const keys = ['objective_subtotal', 'default_duration', 'import_summary'];
  for (const lang of LANGS) {
    const L = labels(lang);
    for (const k of keys) assert.ok(!bad[lang].test(L(k, one)), lang + ':' + k + ': ' + L(k, one));
  }
  assert.equal(labels('en')('objective_subtotal', { correct: 7, total: 9 }), 'Correct on automatically checked questions: 7 of 9');
  assert.equal(labels('sv')('objective_subtotal', { correct: 1, total: 1 }), 'Rätt på automatiskt rättade frågor: 1 av 1');
});

test('every label has both baseline texts with exactly its placeholders', () => {
  for (const [key, names] of Object.entries(registry.keys)) {
    for (const lang of LANGS) {
      const text = registry.baseline[lang][key];
      assert.equal(typeof text, 'string', lang + ':' + key);
      const found = [...new Set((text.match(/\{([a-z_]+)\}/g) || []).map((x) => x.slice(1, -1)))].sort();
      assert.deepEqual(found, names.slice().sort(), lang + ':' + key);
    }
  }
});
