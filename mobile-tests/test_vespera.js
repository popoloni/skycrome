/* node test_vespera.js [directory containing mobile-app and cielo]
 * Use the real profile menu, revise, commit and undo code, with mocked media and network.
 * No external packages or telescope data needed.
 */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const app = process.argv[2] || path.join(__dirname, '..');
const source = fs.readFileSync(path.join(app, 'mobile-app/web/app.js'), 'utf8');
const lang = fs.readFileSync(path.join(app, 'cielo/locales/web.py'), 'utf8');
function section(first, after) {
  const pos = source.indexOf(first);
  const end = source.indexOf(after, pos);
  assert(pos >= 0 && end > pos);
  return source.slice(pos, end);
}
const profile = section('function vesperaChoice(', '// Adaptive suggestions');
for (const [, phrase] of profile.matchAll(/tr\('([^']+)'/g))
  assert(lang.includes("'" + phrase + "': "), 'Missing English translation for ' + phrase);
assert(source.includes('...autoChoices(desc),vesperaChoice(desc)'));
const code = [
  section('function commit()', 'const controls='),
  section('async function restore(', "on('undo',"),
  section('function revise(', "on('reset',"),
  profile
].join('\n');

function harness(choice = 'B', linear = true) {
  const selected = {profile: 'Linear', linear, mosaic: null, module: null, options: {advanced: {sky_target: 20}}};
  const vote = choice === null ? null : choice === 'none'
    ? {kind: 'rejected', choice, recipe: null}
    : {kind: 'chosen', choice, recipe: selected};
  const recipe = {profile: 'Initial', linear: null, mosaic: null, module: null, options: {contrast: 0.4}};
  const desc = {profiles: {Initial: {}, Linear: {}}, vespera: vote};
  const clone = obj => JSON.parse(JSON.stringify(obj));
  const ctx = {
    recipe, desc, clone,
    base: clone(recipe), frame: 'current', locked: false, modal: {open: true},
    back: [], forward: [], renders: 0, calls: [],
    eq: (a, b) => JSON.stringify(a) === JSON.stringify(b),
    tr: (key, args={}) => key.replace('{variant}', args.variant),
    row(glyph, title, hint, click) {
      return {title, hint, click, isConnected: true, setAttribute(k,v) {this[k]=v},lastElementChild:{replaceWith(){}}};
    },
    async api(route, args) {
      ctx.calls.push([route, args]);
      return {...desc, linear: args.linear};
    },
    close() {ctx.modal.open = false},
    queueRender() {ctx.renders++},
    historyButtons() {}, input() {}, updateLabels() {}, showEditor() {}, notify() {}, icon() {}
  };
  vm.runInNewContext(code, ctx);
  return ctx;
}
async function run(){
  const empty = harness(null);
  assert.equal(empty.vesperaChoice(empty.desc), null);
  const rejected = harness('none');
  const disabled = rejected.vesperaChoice(rejected.desc);
  assert(disabled.disabled);
  await disabled.click();
  assert.equal(rejected.renders, 0);
  assert.equal(rejected.calls.length, 0);
  const classic = harness('classic',null);
  const saved = classic.vesperaChoice(classic.desc);
  assert.match(saved.hint, /Auto Classic/);
  await saved.click();
  assert.equal(classic.calls.length, 0);
  assert.equal(classic.renders, 1);
  for(const name of ['A','B']){
    const c = harness(name);
    const item = c.vesperaChoice(c.desc);
    assert(item.hint.includes(name+' · '));
    await Promise.all([item.click(),item.click()]);
    assert.equal(c.calls.length,1);
    assert.equal(c.calls[0][0], 'describe');
    assert.equal(c.calls[0][1].linear,true);
    assert.equal(c.calls[0][1].frame,'current');
    assert.equal(c.desc.linear,true);
    assert.equal(c.recipe.profile,'Linear');
    assert.equal(c.back.length,1);
    assert.equal(c.renders,1);
    assert.equal(c.vesperaChoice(c.desc)['aria-current'],'true');
    assert.notEqual(c.recipe.options.advanced,c.desc.vespera.recipe.options.advanced);
    await c.restore(c.back,c.forward);
    assert.equal(c.recipe.profile, 'Initial');
    assert.equal(c.desc.linear,null);
    await c.restore(c.forward,c.back);
    assert.equal(c.recipe.profile,'Linear');
    assert.equal(c.desc.linear,true);
    assert.equal(c.renders,3);
  }
  for(const interrupt of ['frame','dialog','row','description','edit','lock']){
    const c=harness();
    const item=c.vesperaChoice(c.desc);
    const pending=item.click();
    if(interrupt==='frame')c.frame='another';
    if(interrupt==='dialog')c.modal.open=false;
    if(interrupt==='row')item.isConnected=false;
    if(interrupt==='description')c.desc={...c.desc};
    if(interrupt==='edit')c.recipe={...c.recipe};
    if(interrupt==='lock')c.locked=true;
    await pending;
    assert.equal(c.renders,0,interrupt);
    assert.equal(c.back.length,0);
    assert.equal(c.recipe.profile,'Initial');
  }
  for(const problem of ['network','profile']){
    const c=harness();
    const item=c.vesperaChoice(c.desc);
    c.api=async()=>{if(problem==='network')throw Error('offline');return {profiles:{}}};
    await assert.rejects(item.click());
    assert.equal(c.renders,0);
    assert(!item.disabled);
  }
  console.log('PASS: bilingual labels, absent and rejected votes, Auto/A/B, undo/redo, no double submit, stale or failed descriptions.');
}
run().catch(err=>{console.error(err);process.exitCode=1});
