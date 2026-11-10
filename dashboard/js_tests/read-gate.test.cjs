const {test} = require('node:test');
const assert = require('node:assert/strict');
const {createReadGate} = require('../../static/read-gate.js');

test('rapid repeated clicks share one in-flight read and its five-second result', async () => {
  let now = 0, calls = 0, finish;
  const gate = createReadGate(() => {calls++; return new Promise(resolve => {finish = resolve;});}, {now: () => now});
  const first = gate.read('list');
  assert.equal(gate.read('list'), first);
  await Promise.resolve();
  now = 8000; // Even a slow request is never started twice.
  assert.equal(gate.read('list'), first);
  finish({count: 1});
  await first;
  now = 12999;
  assert.equal(gate.read('list'), first);
  assert.equal(calls, 1);
  now = 13000;
  const next = gate.read('list');
  await Promise.resolve();
  assert.equal(calls, 2);
  finish({count: 2});
  assert.deepEqual(await next, {count: 2});
});

test('different filters/detail IDs are independent and errors have a cooldown', async () => {
  let now = 0, calls = 0;
  const gate = createReadGate(async key => {calls++; if (key === 'bad') throw Error('offline'); return key;}, {now: () => now});
  assert.deepEqual(await Promise.all([gate.read('a'), gate.read('b')]), ['a', 'b']);
  await assert.rejects(gate.read('bad'), /offline/);
  await assert.rejects(gate.read('bad'), /offline/);
  assert.equal(calls, 3);
  now = 5000;
  await assert.rejects(gate.read('bad'), /offline/);
  assert.equal(calls, 4);
});

test('a save invalidates completed reads', async () => {
  let value = 'old';
  const gate = createReadGate(async () => value);
  assert.equal(await gate.read('list'), 'old');
  value = 'saved';
  gate.invalidate();
  assert.equal(await gate.read('list'), 'saved');
});

test('a save during a slow read waits then loads once without reusing old data', async () => {
  let calls = 0, finish;
  const gate = createReadGate(() => {calls++; return new Promise(resolve => {finish = resolve;});});
  const old = gate.read('list');
  await Promise.resolve();
  gate.invalidate();
  const fresh = gate.read('list'), duplicate = gate.read('list');
  assert.equal(calls, 1);
  finish('old');
  await old;
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(calls, 2);
  finish('saved');
  assert.deepEqual(await Promise.all([fresh, duplicate]), ['saved', 'saved']);
});
