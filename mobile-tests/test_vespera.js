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
const i18n = fs.readFileSync(path.join(app, 'mobile-app/web/i18n.js'), 'utf8');
function translations(language) {
  // Exercise the runtime formatter with the app's single-line English labels.
  const en = Object.fromEntries([...lang.matchAll(/^    '([^']+)': '([^']*)',/gm)].map(([,k,v])=>[k,v]));
  const ctx = {window: {}, document: {documentElement: {}}};
  vm.runInNewContext(i18n, ctx)({language, messages:{en, it:{}}, templates:{en:[], it:[]}, nested:[]});
  return ctx.window.SkyI18n;
}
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
assert(source.includes("vesperaChoice(desc,'02C'),vesperaChoice(desc,'02D')"));
const code = [
  section('function commit()', 'const controls='),
  section('async function restore(', "on('undo',"),
  section('function currentDefaults()', 'function updateLabels()'),
  section('function unrefined(', "$('cancel').addEventListener"),
  section('function autoChoices(d){', "on('profile',"),
  profile
].join('\n');

function harness(choice = 'B', linear = true, language = 'it') {
  const selected = {profile: 'Linear', linear, mosaic: null, module: null, options: {advanced: {sky_target: 20}}};
  const vote = choice === null ? null : choice === 'none'
    ? {kind: 'rejected', choice, recipe: null}
    : {kind: 'chosen', choice, recipe: selected};
  const recipe = {profile: 'Initial', linear: null, mosaic: null, module: null, options: {contrast: 0.4}};
  const desc = {profiles: {Initial: {}, Linear: {}}, fields:{}, suggested:'Linear', vespera: vote};
  const locale = translations(language);
  const elements = {profName: {}, profile: {}};
  const clone = obj => JSON.parse(JSON.stringify(obj));
  const ctx = {
    recipe, desc, clone, i18n: locale, tr: locale.t, elements, tab:'light',
    controls:{show(){}}, $:id=>elements[id], on:(id,fn)=>{elements[id]=fn},
    base: clone(recipe), frame: 'current', locked: false, modal: {open: true},
    back: [], forward: [], renders: 0, calls: [], pendingCommit: false,
    eq: (a, b) => JSON.stringify(a) === JSON.stringify(b),
    row(glyph, title, hint, click) {
      return {title, hint, click, isConnected: true, setAttribute(k,v) {this[k]=v},lastElementChild:{replaceWith(){}}};
    },
    async api(route, args) {
      ctx.calls.push([route, args]);
      return {...desc, linear: args.linear};
    },
    close() {ctx.modal.open = false},
    input() {ctx.pendingCommit=true},
    queueRender() {ctx.pendingCommit=false;ctx.renders++},
    historyButtons() {}, updateLabels() {}, notify(message) {ctx.notification=message}, icon() {}
  };
  vm.runInNewContext(code, ctx);
  return ctx;
}
function refined(language, paired){
  const c=harness('A',true,language);
  // Identical options for each variant ensure the selected marker is checked.
  for(const [key,refine] of [['vespera02','02C'],['vespera02d','02D']]){
    const vote=c.desc[key]=c.clone(c.desc.vespera);
    vote.recipe.refine=refine;
    vote.paired=refine==='02D'||paired;
  }
  return c;
}
async function run(){
  const empty = harness(null);
  for(const version of ['02C','02D'])assert.equal(empty.vesperaChoice(empty.desc,version),null);
  const bad=refined('en',true);
  bad.desc.vespera02d.paired=false;
  assert.equal(bad.vesperaChoice(bad.desc,'02D'),null);
  bad.desc.vespera02d=bad.desc.vespera02;
  assert.equal(bad.vesperaChoice(bad.desc,'02D'),null);
  for(const language of ['it','en'])for(const paired of [true,false]){
    const c=refined(language,paired);
    const choice=version=>c.vesperaChoice(c.desc,version);
    const open=()=>{c.modal.open=true};
    const active=version=>{
      assert.equal(c.recipe.refine,version);
      assert.equal(c.elements.profName.textContent,'Vespera · '+version);
      for(const row of [undefined,'02C','02D'])
        assert.equal(choice(row)['aria-current'],row===version?'true':undefined);
      assert(!c.autoChoices(c.desc)[0]['aria-current']);
    };
    const b=choice('02C');
    assert.equal(b.id,'vespera02c');
    if(language==='en')assert.match(b.hint,paired?/two passes/:/Settings picked/);
    else assert.match(b.hint,paired?/due sviluppi/:/Regolazioni scelte/);
    await b.click();
    active('02C');
    open();
    const d=choice('02D');
    assert.equal(d.id,'vespera02d');
    assert.equal(d.title,'Vespera · 02D');
    assert.match(d.hint,language==='en'?/Corrected edges/:/Bordi corretti/);
    await Promise.all([d.click(),d.click()]);
    assert.equal(c.renders,2);
    assert.match(c.notification,language==='en'?/Choice applied · Vespera · 02D/:/Scelta applicata · Vespera · 02D/);
    active('02D');
    await c.restore(c.back,c.forward);
    active('02C');
    await c.restore(c.forward,c.back);
    active('02D');
    c.elements.reset();
    assert(!c.recipe.refine);
    assert.equal(c.elements.profName.textContent,'Linear');
    await c.restore(c.back,c.forward);
    active('02D');
    open();
    await choice().click();
    assert(!c.recipe.refine);
    assert.equal(choice()['aria-current'],'true');
    await c.restore(c.back,c.forward);
    active('02D');
    open();
    await c.autoChoices(c.desc)[0].click();
    assert(!c.recipe.refine);
    assert.equal(c.autoChoices(c.desc)[0]['aria-current'],'true');
    await c.restore(c.back,c.forward);
    active('02D');
    open();
    c.desc.adaptive={accepted:true,reason:'matched',confidence:.8,level:'family',options:{contrast:.6}};
    await c.autoChoices(c.desc)[1].click();
    assert(!c.recipe.refine);
    assert.equal(c.autoChoices(c.desc)[1]['aria-current'],'true');
  }
  const moving=refined('en',true);
  await moving.vesperaChoice(moving.desc,'02D').click();
  const undo=moving.restore(moving.back,moving.forward);
  moving.frame='other';
  await undo;
  assert.equal(moving.renders,1);
  assert.equal(moving.back.length,1);
  assert.equal(moving.forward.length,0);
  console.log('PASS: optional 02C/02D, bilingual labels, reset, undo/redo and return to Classic or Adaptive.');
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
  for(const version of [undefined,'02C','02D'])for(const interrupt of ['frame','dialog','row','description','edit','lock']){
    const c=refined('it',true);
    const item=c.vesperaChoice(c.desc,version);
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
  for(const version of [undefined,'02C','02D'])for(const problem of ['network','profile']){
    const c=refined('it',true);
    const item=c.vesperaChoice(c.desc,version);
    c.api=async()=>{if(problem==='network')throw Error('offline');return {profiles:{}}};
    await assert.rejects(item.click());
    assert.equal(c.renders,0);
    assert(!item.disabled);
  }
  console.log('PASS: bilingual labels, absent and rejected votes, Auto/A/B, undo/redo, no double submit, stale or failed descriptions.');
}
run().catch(err=>{console.error(err);process.exitCode=1});
