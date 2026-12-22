'use strict';
// Browser storage behavior with fake backends: honest status, no false "saved".

const test = require('node:test');
const assert = require('node:assert/strict');
const { app, makeContext, labels, fakeBackend, T0, HASH } = require('./helpers');

const ST = app.storage;
const S = app.state;

function clock(start) {
  let t = start || T0;
  const f = () => t;
  f.advance = (ms) => (t += ms);
  return f;
}

function setup(backend, c) {
  const cx = makeContext();
  const key = ST.storageKey(cx.identity);
  const store = ST.createStore(backend, key, c || clock());
  store.probe();
  const persist = ST.createPersistence(store, c || clock());
  return { cx, key, store, persist };
}

test('the storage key is study:1:{course_id}:{content_hash}', () => {
  const cx = makeContext();
  assert.equal(ST.storageKey(cx.identity), 'study:1:physics-basics:' + HASH);
});

test('missing or denied storage reports unavailable and never saved', () => {
  for (const backend of [null, fakeBackend({ throwOn: new Set(['setItem']) }), fakeBackend({ throwOn: new Set(['getItem']) })]) {
    const { store, persist, cx } = setup(backend);
    assert.equal(store.available, false);
    assert.equal(persist.status.code, 'unavailable');
    persist.markDirty();
    const r = persist.save(S.serialize(S.emptyState(cx, T0), T0), false);
    assert.deepEqual([r.ok, r.reason], [false, 'unavailable']);
    assert.equal(persist.status.code, 'unavailable');
    assert.equal(persist.dirty, true);
    assert.deepEqual(store.read(), { ok: false, reason: 'unavailable' });
  }
});

test('the probe leaves no key behind', () => {
  const backend = fakeBackend();
  const { store } = setup(backend);
  assert.equal(store.available, true);
  assert.equal(backend.data.size, 0);
});

test('status is not saved before a successful write, then shows the write time', () => {
  const c = clock();
  const backend = fakeBackend();
  const { store, persist, cx, key } = setup(backend, c);
  assert.equal(persist.status.code, 'not_saved_yet');
  persist.markDirty();
  assert.equal(persist.status.code, 'pending');
  c.advance(5000);
  const text = S.serialize(S.emptyState(cx, T0), c());
  const r = persist.save(text, false);
  assert.equal(r.ok, true);
  assert.deepEqual(persist.status, { code: 'saved_at', time: T0 + 5000 });
  assert.equal(persist.dirty, false);
  assert.equal(backend.data.get(key), text);
  assert.equal(store.snapshot, text);
  const L = labels('en');
  assert.equal(ST.statusText(L, persist.status), L('storage_saved_at', { time: L.dateTime(T0 + 5000) }));
});

test('a quota error on write reports failure, keeps the work dirty and never claims saved', () => {
  const backend = fakeBackend({ quotaAfter: 1 });
  const { persist, cx, key } = setup(backend);
  const first = S.serialize(S.emptyState(cx, T0), T0);
  persist.markDirty();
  assert.equal(persist.save(first, false).ok, true);
  persist.markDirty();
  const r = persist.save(first.replace('"s1"', '"s1"'), false);
  assert.equal(r.ok, false);
  assert.equal(r.reason, 'failed');
  assert.equal(persist.status.code, 'write_failed');
  assert.equal(persist.dirty, true);
  assert.equal(backend.data.get(key), first);
  persist.markDirty();
  assert.equal(persist.status.code, 'write_failed', 'a new change does not hide the failure');
  const L = labels('en');
  assert.equal(ST.statusText(L, persist.status), L('storage_write_failed'));
});

test('a corrupt stored value is set aside, not overwritten, until exported or discarded', () => {
  const backend = fakeBackend();
  const cx = makeContext();
  const key = ST.storageKey(cx.identity);
  backend.data.set(key, '{"state_schema_version":"1.0.0", broken');
  const store = ST.createStore(backend, key, clock());
  store.probe();
  const persist = ST.createPersistence(store, clock());
  const read = store.read();
  assert.equal(read.ok, true);
  const parsed = S.parseState(read.text, cx);
  assert.equal(parsed.ok, false);
  store.setCorrupt(read.text);
  persist.refresh();
  assert.equal(persist.status.code, 'corrupt');
  persist.markDirty();
  const text = S.serialize(S.emptyState(cx, T0), T0);
  const r = persist.save(text, false);
  assert.deepEqual([r.ok, r.reason], [false, 'corrupt']);
  assert.equal(persist.status.code, 'corrupt');
  assert.equal(backend.data.get(key), '{"state_schema_version":"1.0.0", broken', 'raw value preserved');
  store.releaseCorrupt();
  const after = persist.save(text, false);
  assert.equal(after.ok, true, 'writes resume after export');
  assert.equal(persist.status.code, 'saved_at');
  assert.equal(backend.data.get(key), text);
});

test('discarding a corrupt value removes it and allows saving', () => {
  const backend = fakeBackend();
  const cx = makeContext();
  const key = ST.storageKey(cx.identity);
  backend.data.set(key, 'not json');
  const store = ST.createStore(backend, key, clock());
  store.probe();
  const persist = ST.createPersistence(store, clock());
  store.setCorrupt(store.read().text);
  assert.equal(store.discardStored(), true);
  assert.equal(backend.data.has(key), false);
  persist.markDirty();
  assert.equal(persist.save(S.serialize(S.emptyState(cx, T0), T0), false).ok, true);
});

test('a write from another tab is detected as a conflict and not overwritten', () => {
  const backend = fakeBackend();
  const a = setup(backend);
  const b = setup(backend);
  const s0 = S.serialize(S.emptyState(a.cx, T0), T0);
  a.persist.markDirty();
  assert.equal(a.persist.save(s0, false).ok, true);
  b.store.adopt(backend.data.get(a.key));
  const fromB = s0.replace('"saved_at_ms":' + T0, '"saved_at_ms":' + (T0 + 1));
  b.persist.markDirty();
  assert.equal(b.persist.save(fromB, false).ok, true);
  a.persist.markDirty();
  const mine = s0.replace('"saved_at_ms":' + T0, '"saved_at_ms":' + (T0 + 2));
  const r = a.persist.save(mine, false);
  assert.deepEqual([r.ok, r.reason], [false, 'conflict']);
  assert.equal(a.persist.status.code, 'conflict');
  assert.equal(backend.data.get(a.key), fromB, "the other tab's value is kept");
  a.persist.markDirty();
  assert.equal(a.persist.status.code, 'conflict');
  const forced = a.persist.save(mine, true);
  assert.equal(forced.ok, true, 'keep this version overwrites after an explicit choice');
  assert.equal(a.persist.status.code, 'saved_at');
  assert.equal(backend.data.get(a.key), mine);
});

test('storage events and lifecycle checks detect external changes', () => {
  const backend = fakeBackend();
  const { store, persist, key, cx } = setup(backend);
  const s0 = S.serialize(S.emptyState(cx, T0), T0);
  persist.markDirty();
  persist.save(s0, false);
  assert.equal(store.checkExternal(s0), false);
  assert.equal(store.checkExternal(), false);
  backend.data.set(key, s0 + ' ');
  assert.equal(store.checkExternal(), true);
  persist.refresh();
  assert.equal(persist.status.code, 'conflict');
  store.adopt(backend.data.get(key));
  persist.refresh();
  assert.notEqual(persist.status.code, 'conflict');
  assert.equal(store.checkExternal(null), true, 'removal by another tab is a change');
});

test('loaded state reports saved only after reading the stored envelope', () => {
  const backend = fakeBackend();
  const { store, persist, key, cx } = setup(backend);
  const s0 = S.serialize(S.emptyState(cx, T0), T0);
  backend.data.set(key, s0);
  const read = store.read();
  assert.equal(S.parseState(read.text, cx).ok, true);
  store.adopt(read.text);
  persist.loaded();
  assert.equal(persist.status.code, 'saved');
  const L = labels('sv');
  assert.equal(ST.statusText(L, persist.status), L('storage_saved'));
});

test('a read that throws after the probe is reported as failed', () => {
  const backend = fakeBackend();
  const { store } = setup(backend);
  backend.getItem = () => {
    throw new Error('SecurityError');
  };
  assert.deepEqual(store.read(), { ok: false, reason: 'failed' });
  const w = store.write('x', false);
  assert.deepEqual([w.ok, w.reason], [false, 'failed']);
});
