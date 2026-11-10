const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');

function screen() {
  const elements = new Map(), requests = [], timers = [], events = new Map();
  class Element {
    constructor() {this.value = ''; this.dataset = {}; this.children = []; this.textContent = ''; this.open = false; this.checked = false; this.listeners = new Map();}
    append(...items) {this.children.push(...items);}
    replaceChildren(...items) {this.children = items;}
    get options() {return this.children;}
    setAttribute() {}
    querySelector() {return null;}
    addEventListener(name, fn) {this.listeners.set(name, fn);}
    showModal() {this.open = true;}
    close() {this.open = false; this.listeners.get('close')?.();}
    focus() {}
    select() {}
    scrollIntoView() {}
  }
  const get = id => {if (!elements.has(id)) elements.set(id, new Element()); return elements.get(id);};
  const document = {body: new Element(), hidden: false, getElementById: get, createElement: () => new Element(), querySelector: () => null};
  const context = vm.createContext({
    document, location: {search: '', assign() {}}, URLSearchParams, Intl, Date,
    performance: {now: () => 0}, navigator: {},
    window: {addEventListener: (name, fn) => events.set(name, fn)},
    setTimeout: (fn, delay) => {timers.push({fn, delay}); return timers.length;}, clearTimeout() {},
    Option: class extends Element {constructor(text, value) {super(); this.textContent = text; this.value = value;}},
    fetch: url => new Promise(resolve => requests.push({url, finish: data => resolve({ok: true, status: 200, json: async () => data})})),
  });
  for (const file of ['read-gate.js', 'event-rewards.js']) vm.runInContext(fs.readFileSync(path.join(__dirname, '../../static', file), 'utf8'), context);
  return {get, document, requests, timers, events};
}
const flush = () => new Promise(resolve => setImmediate(resolve));
const listing = total => ({cohorts: [], participants: [], page: 1, pages: 1, count: total, stats: {total, achieved: 0, ready: 0, claimed: 0}});
const participant = id => ({user_uuid: id, nickname: 'MLO_1기_01', name: id, cohort_label: 'MLO 1기', username: id, stages: [], egg_checks: [], history: []});

test('initial load, repeated refresh and a slow automatic refresh share one request', async () => {
  const ui = screen();
  await flush();
  for (let i = 0; i < 10; i++) ui.get('refresh').onclick();
  ui.get('autoRefresh').checked = true;
  assert.equal(ui.timers[0].delay, 5000);
  const automatic = ui.timers[0].fn();
  await flush();
  assert.equal(ui.requests.length, 1);
  ui.requests[0].finish(listing(3));
  await automatic;
  await flush();
  assert.equal(ui.get('total').textContent, 3);
  assert.equal(ui.timers[1].delay, 5000);
  await ui.get('refresh').onclick();
  assert.equal(ui.requests.length, 1);
});

test('late responses cannot replace a newer filter selection', async () => {
  const ui = screen();
  await flush();
  ui.get('cohort').value = 'mlo-2';
  ui.get('cohort').onchange();
  await flush();
  assert.equal(ui.requests.length, 2);
  assert.match(ui.requests[1].url, /cohort=mlo-2/);
  ui.requests[1].finish(listing(2));
  await flush();
  ui.requests[0].finish(listing(99));
  await flush();
  assert.equal(ui.get('total').textContent, 2);
});

test('a late detail response cannot open the previous participant', async () => {
  const ui = screen();
  await flush();
  ui.requests[0].finish(listing(0));
  await flush();
  const edit = ui.events.get('dashboard:edit-name');
  const first = edit({detail: {user_uuid: 'a'}});
  const second = edit({detail: {user_uuid: 'b'}});
  await flush();
  ui.requests[2].finish({participant: participant('b')});
  await second;
  ui.requests[1].finish({participant: participant('a')});
  await first;
  assert.equal(ui.get('detailUuid').value, 'b');
});

test('automatic queries are off by default and pause in a hidden tab', async () => {
  const ui = screen();
  await flush();
  ui.requests[0].finish(listing(0));
  await flush();
  await ui.timers[0].fn();
  assert.equal(ui.requests.length, 1);
  ui.get('autoRefresh').checked = true;
  ui.document.hidden = true;
  await ui.timers[1].fn();
  assert.equal(ui.requests.length, 1);
});
