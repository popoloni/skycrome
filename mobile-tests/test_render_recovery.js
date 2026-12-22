/* node mobile-tests/test_render_recovery.js [project directory]
 * Exercise lost loopback replies without waiting on the wall clock or iOS.
 */
'use strict';
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const assert=require('node:assert/strict');
const root=process.argv[2]||path.join(__dirname,'..');
const src=fs.readFileSync(path.join(root,'mobile-app/web/app.js'),'utf8');
function section(first,end) {
  const pos=src.indexOf(first), last=src.indexOf(end,pos);
  assert(pos>=0&&last>pos);
  return src.slice(pos,last);
}
const pending=new Map(),calls=[],events=[],aborts=[],errors=[];
const turn=()=>new Promise(r=>setImmediate(r));
const never=()=>new Promise(()=>{});
let next=0,stalled='render';
const ctx={
  AbortController,epoch:0,timer:0,dirty:false,locked:false,needsSync:false,pendingCommit:false,
  abortDecode:null,accepted:{seq:4},layer:'final',frame:1,
  setTimeout(fn,ms){pending.set(++next,{fn,ms});return next},
  clearTimeout(id){pending.delete(id)},
  status(){},notify(){},failure(e){errors.push(e.name)},lock(v){ctx.locked=v},
  fetch:async (url,options)=>{
    const action=url.slice(4);
    if(action==='ui')events.push(JSON.parse(options.body).event);
    else calls.push(action);
    if(stalled===action){
      stalled='';
      options.signal.addEventListener('abort',()=>aborts.push(action));
      // Simulate silence after headers, including a transport that ignores abort.
      return {ok:true,json:never};
    }
    const value=action==='state'?{kind:'export',seq:5,busy:false,message:'done'}:{seq:5};
    return {ok:true,json:async()=>value};
  }
};
vm.runInNewContext([
  section('async function bounded(', 'const imgURL='),
  section('function release(', 'function full('),
  section('async function decodeLayers(', 'function onlyGreenChanged('),
  section('async function watch(', 'function queueRender(')
].join('\n'),ctx);
function expire(){
  assert.equal(pending.size,1,'deadline not cleared or missing');
  const [id,{fn}]=[...pending][0];pending.delete(id);fn();
}
(async()=>{
  const delayed=ctx.launch('render');await turn();
  const save=ctx.launch('export');await turn();
  assert(ctx.locked);assert.deepEqual(calls,['render']);
  expire();
  await Promise.all([delayed,save]);
  assert.deepEqual(calls,['render','export','state']);
  assert.deepEqual(aborts,['render']);
  assert.deepEqual(errors,[]);
  assert(!ctx.locked);assert.equal(pending.size,0);

  stalled='state';
  const save2=ctx.launch('export');await turn();expire();await save2;await turn();
  assert.deepEqual(calls.slice(3),['export','state']); // never retry an export
  assert.deepEqual(errors,['TimeoutError']);assert.deepEqual(events,['timeout']);
  assert(!ctx.locked);assert.equal(pending.size,0);
  await ctx.launch('export');assert(!ctx.locked);
  assert.deepEqual(calls.slice(5),['export','state']);

  let finish;
  const closed=[];
  const image=k=>({close:()=>closed.push(k)});
  ctx.level=async key=>key==='stars'?new Promise(r=>{finish=r}):image(key);
  const old=image('original');
  const job=ctx.decodeLayers({media:{final:'final',diffuse:'diffuse',stars:'stars'}},{},old,false,ctx.epoch);
  await turn();expire();
  await assert.rejects(job,{name:'TimeoutError'});
  assert.deepEqual(closed.sort(),['diffuse','final']);
  finish(image('stars'));await turn();
  assert.deepEqual(closed.sort(),['diffuse','final','stars']); // reused original stays alive
  assert.equal(ctx.abortDecode,null);assert.equal(pending.size,0);
  console.log('PASS lost acknowledgment, stalled state, single export and late bitmap cleanup.');
})().catch(err=>{console.error(err);process.exitCode=1});
