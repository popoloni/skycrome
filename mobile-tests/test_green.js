/* node mobile-tests/test_green.js [directory containing mobile-app]
 * Real range control, editor callbacks, undo history and render timer. Simulate
 * WebKit omitting "change" and a synchronous reply from the image worker.
 */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const web = path.join(process.argv[2] || path.join(__dirname, '..'), 'mobile-app/web');
const app = fs.readFileSync(path.join(web, 'app.js'), 'utf8');
function section(first, after) {
  const start = app.indexOf(first), end = app.indexOf(after, start);
  assert(start >= 0 && end > start, 'Missing app section ' + first);
  return app.slice(start, end);
}

// Use a virtual clock to distinguish normal release from the safety timeout.
let now = 0, id = 0;
const timers = new Map();
function tick(ms) {
  const end = now + ms;
  for (let count = 0; timers.size; count++) {
    const [key, job] = [...timers].sort((a,b) => a[1].at - b[1].at)[0];
    if (job.at > end) break;
    assert(count < 100, 'Timer did not settle');
    timers.delete(key);
    now = job.at;
    job.fn();
  }
  now = end;
}
function element(tagName) {
  const events = {};
  return {
    tagName, isConnected: true, children: [], dataset: {},
    style: {setProperty() {}}, classList: {add() {}, toggle() {}},
    append(...nodes) {this.children.push(...nodes)},
    replaceChildren(...nodes) {this.children = nodes},
    setAttribute() {},
    addEventListener(type, fn) {(events[type] ||= []).push(fn)},
    fire(type) {
      const event = {type, target:this, currentTarget:this, pointerId:1, pointerType:'touch'};
      for (const fn of events[type] || []) fn(event);
    }
  };
}
const elements = {}, renders = [];
const $ = name => elements[name] ||= element('div');
const ctx = {
  $, window: element('window'), document: {createElement: element, body: element('body')},
  tr: s => s, sec: String, abortDecode: null, endOpening() {}, displayLayer() {}, redraw() {}, uiEvent() {},
  setTimeout(fn, ms) {timers.set(++id, {fn, at:now + ms}); return id},
  clearTimeout(key) {timers.delete(key)},
  launch(action, payload) {
    assert.equal(action, 'render');
    assert.equal(payload.frame, 'TEST_MOSAIC');
    renders.push(payload.recipe.options.advanced.suppress_green);
    ctx.complete(payload);
  }
};
vm.runInNewContext([
  fs.readFileSync(path.join(web, 'controls.js'), 'utf8'),
  section('const clone=', 'const sleep='),
  section('const body=document.body;', 'function currentDefaults('),
  section('function setEditorState(', 'async function install('),
  'const SkyControls = window.SkyControls;',
  section('function queueRender(', 'async function restore('),
  `frame = 'TEST_MOSAIC';
   desc = {width:683, height:2048};
   recipe = {profile:'Linear', linear:true, options:{advanced:{suppress_green:0}}};
   function complete(payload) {
     accepted = {...payload, seq:(accepted?.seq || 2) + 1};
     setEditorState(false);
   }
   complete(keyFor());
   controls.show('color', recipe, [], {});
   function state() {return {dirty, locked, undo:back.length, value:accepted.recipe.options.advanced.suppress_green}} `
].join('\n'), ctx);
const slider = $('controlPane').children[1].children.flatMap(row => row.children)
  .find(item => item.dataset.key === 'advanced.suppress_green');
assert.equal(slider.type, 'range');
function drag(...values) {
  slider.fire('pointerdown');
  for (const value of values) {
    slider.value = String(value);
    slider.fire('input');
  }
  assert.equal($('status').dataset.stage, 'preview');
}
function settled(expected, delay = 300) {
  tick(delay);
  assert.deepEqual(renders, expected);
  const {dirty, locked, undo, value} = ctx.state();
  assert.equal(dirty, false, 'Preview remained active after release');
  assert.equal(locked, false);
  assert.equal(undo, expected.length, 'Duplicate or missing undo entry');
  assert.equal(value, Number(slider.value), 'Result differs from the slider');
  assert.equal($('status').dataset.stage, 'ready');
  tick(1200);
  assert.deepEqual(renders, expected, 'Late duplicate render');
}

drag(20, 70, 100);
slider.fire('pointerup');
slider.fire('touchend');
slider.fire('change');
assert.deepEqual(renders, []);
settled([100]);
drag(90, 40, 100); // Final value equals the starting value, so no change event.
slider.fire('pointerup');
settled([100]);
drag(50, 100); // Same gesture with no release either.
settled([100], 1200);
drag(93, 86);
slider.fire('pointercancel');
slider.fire('lostpointercapture');
settled([100, 86]);
drag(70);
slider.fire('blur');
settled([100, 86, 70]);
drag(54, 35); // No change, release, cancellation or blur at all.
settled([100, 86, 70, 35], 1200);
drag(62, 100);
slider.fire('change');
slider.fire('pointerup');
slider.fire('blur');
settled([100, 86, 70, 35, 100]);
console.log('Reduce green slider recovery OK');
