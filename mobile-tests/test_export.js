/* node mobile-tests/test_export.js [path to project]
 * Run the actual export panel and result watcher against lightweight UI and iOS doubles.
 */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const root = process.argv[2] || path.join(__dirname, '..');
const read = file => fs.readFileSync(path.join(root, file), 'utf8');
const src = read('mobile-app/web/app.js');
function section(first, after) {
  const pos = src.indexOf(first), end = src.indexOf(after, pos);
  assert(pos >= 0 && end > pos);
  return src.slice(pos, end);
}
const code = section('async function watch(', 'let serial=') +
             section('const outLabels=', '// Translate the displayed journal');
const labels = read('cielo/locales/web.py') + read('cielo/locales/mobile.py');
const en = Object.fromEntries([...labels.matchAll(/^    '([^']+)':\s*'([^']*)',/gm)]
    .map(([,k,v])=>[k,v]));
function harness(native = true, language = 'it') {
  const ctx = {window: {}, document: {documentElement: {}}};
  vm.runInNewContext(read('mobile-app/web/i18n.js'),ctx)(
    {language,messages:{en,it:{}},templates:{en:[],it:[]},nested:[]});
  const controls = {
    hasNative:native, chosenOutputs:{}, dirty:false, locked:false, tr:ctx.window.SkyI18n.t,
    desc:{width:1600,height:900,available:{layers:true,compare:true,solve:false,master:true,png16:true}},
    button:(label,click)=>({label,click}),row:(_,label,hint,click)=>({label,hint,click}),
    checkbox(label,checked=false){const box={checked};return {box,node:{label,box}}},
    p:text=>({textContent:text}),head:text=>({textContent:text}),entry:()=>({value:''}),field:(label,box)=>({label,box}),
    link:(id,name)=>({id,name}),sheet(title,...items){controls.modal={title,items:items.filter(Boolean)}},
    on(_id,fn){controls.open=fn},close(){controls.modal=null},
    keyFor:()=>({frame:'current',recipe:{contrast:.32}}),
    launch(action,data){controls.lock(true); controls.request={action,...data}},
    epoch:4,opening:null,lock(value){controls.locked=value},status(){},notify(s){controls.note=controls.tr(s)},
    api:async route=>{assert.equal(route,'state');return controls.state},
    item(label){return controls.modal.items.find(item=>item.label===controls.tr(label))},
    click(label){return controls.item(label).click()},
    box(name){return controls.modal.items.find(item=>item.box?.name===name).box}
  };
  vm.runInNewContext(code,controls);
  controls.open();
  return controls;
}
const files = [
  {id:'p',name:'M33_finale.png',size:1024},
  {id:'r',name:'M33_rapporto.json',size:330}
];
function tiff(language,nativeUI=true) {
  const c=harness(nativeUI,language);
  Object.assign(c.desc,{width:683,height:2048,nativeSize:[1600,4800]});
  c.open();
  return c;
}
async function nativeExport(language) {
  for(const size of [undefined,null,[],[1600,900],[0,2400]]){
    const c=harness(false,language);
    c.desc.nativeSize=size;
    c.open();
    assert(!c.modal.items.some(i=>i.box?.name==='native'));
    c.click('Prepara download');
    assert(!('native' in c.request));
  }
  for(const [nativeUI,label] of [[true,'Salva in File'],[true,'Salva PNG in Foto'],[true,'Scegli singoli file'],
      [false,'Prepara download'],[false,'Salva in archivio']]){
    const c=tiff(language,nativeUI);
    assert.equal(c.box('native').checked,true);
    assert.match(c.modal.items[0].textContent,/1600 × 4800 px/);
    assert.match(c.modal.items[1].label,language==='en'?/Original TIFF resolution/:/Risoluzione del TIFF originale/);
    assert.match(c.modal.items[2].textContent,language==='en'?/Preview · 683 × 2048 px/:/Anteprima · 683 × 2048 px/);
    c.box('png16').checked=c.box('layers').checked=true;
    c.click(label);
    assert.equal(c.request.native,true);
    assert(!('native' in c.request.outputs));
    assert(c.request.outputs.png16&&c.request.outputs.layers);
    assert.equal(c.request.archive,label==='Salva in archivio');
  }
  const small=tiff(language);
  small.box('native').checked=false;
  small.click('Salva in archivio');
  assert.equal(small.request.native,false);
  assert.equal(small.request.archive,true);
  const web=tiff(language,false);
  web.box('native').checked=false;
  web.box('native').onchange();
  assert.match(web.modal.items[0].textContent,/683 × 2048 px/);
  web.click('Mappa online facoltativa');
  web.click('Indietro');
  assert.equal(web.box('native').checked,false);
  web.click('Mappa online facoltativa');
  web.item('Chiave API').box.value='test';
  web.item('Autorizzo l’invio ad Astrometry.net per questa esportazione').box.checked=true;
  web.click('Invia coordinate ed esporta');
  assert.equal(web.request.native,false);
  for(const late of [false,true]){
    const c=tiff(language);
    const nodes={loading:{hidden:true},cancel:{setAttribute(k,v){this[k]=v}},pickerHint:{},loadText:{}};
    c.$=id=>nodes[id];
    c.click('Salva in File');
    c.state={kind:'export',busy:true,cancellable:true,seq:7,message:'TIFF'};
    let cancels=0;
    c.api=async(route,payload)=>{
      if(route==='state')return c.state;
      assert.equal(route,'cancel');
      assert.deepEqual({...payload},{seq:7});
      cancels++;
      c.state=late?{kind:'export',busy:true,cancellable:false,seq:7}:{kind:'cancel',seq:8};
      return {seq:c.state.seq};
    };
    c.sleep=async()=>{
      if(!cancels){
        assert.equal(nodes.loading.hidden,false);
        assert.equal(nodes.cancel['aria-label'],language==='en'?'Cancel export':'Annulla esportazione');
        await c.cancelExport();
      }else{
        assert.equal(nodes.loading.hidden,true);
        await c.cancelExport();
        c.state={kind:'export',seq:7,message:'Esportazione completata'};
      }
    };
    c.endOpening=c.readyStatus=()=>{};
    await c.watch(7,4);
    assert.equal(c.locked,false);
    assert.equal(nodes.loading.hidden,true);
    assert.equal(nodes.cancel['aria-label'],language==='en'?'Cancel opening':'Annulla apertura');
    assert.equal(cancels,1);
    assert.equal(!!c.note,late);
  }
}
async function test(language) {
  await nativeExport(language);
  for (const [label,destination] of [['Salva in File','file'],['Salva PNG in Foto','photo'],['Condividi','share']]) {
    const c=harness(true,language);
    assert.equal(c.box('archive').checked,false);
    c.box('layers').checked=true;
    c.click(label);
    assert.equal(c.request.action,'export');
    assert.equal(c.request.destination,destination);
    assert.equal(c.request.archive,false);
    assert.equal(c.request.outputs.layers,true);
    assert.equal(c.request.outputs.solve,false);
    assert.equal(c.locked,true);
    c.state={seq:3,kind:'export',busy:false,saved:null,message:'Esportazione completata'};
    await c.watch(3,4);
    assert.equal(c.locked,false);
    assert.equal(c.modal,null);
    assert.equal(c.note,language==='en'?'Export complete':'Esportazione completata');
  }
  const a=harness(true,language);
  a.box('archive').checked=true;
  a.box('master').checked=true;
  assert.throws(()=>a.click('Salva PNG in Foto'),/PNG/);
  assert.equal(a.request,undefined);
  a.click('Salva in File');
  assert.equal(a.request.archive,true);
  assert.equal(a.request.outputs.master,true);
  a.state={seq:5,kind:'export',message:'Esportazione completata e salvata in archivio'};
  await a.watch(5,4);
  assert.match(a.note,language==='en'?/archive/:/archivio/);
  a.open();
  assert.equal(a.box('archive').checked,false);
  const individual=harness(true,language);
  individual.click('Scegli singoli file');
  assert.equal(individual.request.archive,false);
  assert.equal(individual.request.destination,undefined);
  individual.state={seq:6,kind:'export',saved:{temporary:true,folder:'',files}};
  await individual.watch(6,4);
  const checks=individual.modal.items.filter(i=>i.box);
  assert.equal(checks[0].box.checked,true);
  assert.equal(checks[1].box.checked,false);
  checks[1].box.checked=true;
  assert.throws(()=>individual.click('Salva PNG in Foto'),/PNG/);
  checks[0].box.checked=false;
  individual.click('Salva in File');
  assert.equal(individual.request.action,'share');
  assert.deepEqual(Array.from(individual.request.ids),['r']);
  const web=harness(false,language);
  assert.equal(web.item('Salva PNG in Foto'),undefined);
  web.click('Prepara download');
  assert.equal(web.request.archive,false);
  web.state=individual.state;
  await web.watch(6,4);
  assert.equal(web.modal.title,language==='en'?'Files ready':'File pronti');
  assert.equal(web.modal.items.filter(i=>i.id).length,2);
  assert.equal(web.item('Torna all’archivio'),undefined);
  web.open();
  web.click('Salva in archivio');
  assert.equal(web.request.archive,true);
  assert.equal(web.request.destination,undefined);
  const online=harness(true,language);
  online.box('archive').checked=true;
  online.click('Mappa online facoltativa');
  online.click('Indietro');
  assert.equal(online.box('archive').checked,true);
  online.box('archive').checked=false;
  online.click('Mappa online facoltativa');
  online.item('Chiave API').box.value='test';
  assert.throws(()=>online.click('Invia coordinate ed esporta'),/consenso/);
  online.item('Autorizzo l’invio ad Astrometry.net per questa esportazione').box.checked=true;
  online.click('Invia coordinate ed esporta');
  assert.equal(online.request.action,'online');
  assert.equal(online.request.confirm,true);
  assert.equal(online.request.archive,false);
}
Promise.all(['it','en'].map(test)).then(()=>console.log('Export UI, native and browser, IT/EN passed.'))
  .catch(error=>{console.error(error);process.exitCode=1});
