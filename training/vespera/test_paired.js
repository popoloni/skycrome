'use strict';
// Run 'node test_paired.js' with Node >=18, no internet or dependencies.
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const assert=require('node:assert/strict');
const page=fs.readFileSync(path.join(__dirname,'paired.html'),'utf8');
const ids=[...page.matchAll(/\bid="([^"]+)"/g)].map(r=>r[1]);
const data=Array.from({length:32},(_,i)=>({key:'frame'+i,group:'field'+i,sha256:String(i).padStart(64,'0'),title:'Title',source:[4000,3000],dims:[2048,1536],xy:[.48,.5]}));
const batch='Skycrome.Ves02.simulated';
const script=page.match(/<script>([\s\S]+?)<\/script>/)[1].replace('__DATA__',JSON.stringify(data)).replace('__PREFS__',JSON.stringify(batch));
const storage={};
function run(width,blocked=false){
 const map={},handlers={},boxes=[];
 let copied=false,downloaded=false;
 class E{
  constructor(id){
   this.id=id;this.options=[];this.style={};
   this.clientWidth=width;this.clientHeight=300;
   this.classList={toggle:(name,val)=>{this[name]=val}};
   if(id)map[id]=this;
  }
  setAttribute(a,b){this[a]=b}
  appendChild(x){this.options.push(x);if(x.id)map[x.id]=x}
  insertBefore(x){this.options.unshift(x)}
  addEventListener(a,b){this[a]=b}
  select(){}
  setSelectionRange(){}
  focus(){}
  remove(){}
  click(){if(!this.disabled&&this.onclick)this.onclick()}
  setPointerCapture(){}
  getBoundingClientRect(){
   const w=parseFloat(this.style.width)||width,h=parseFloat(this.style.height)||300;
   const tr=(this.style.transform||'').match(/translate\(([0-9.e+-]+)px,([0-9.e+-]+)px\)/);
   return {width:w,height:h,left:tr?+tr[1]:0,top:tr?+tr[2]:0}
  }
 }
 for(const i of ids)new E(i);
 for(const slot of [1,2]){
  const b=new E();boxes.push(b);b.firstElementChild=map['img'+slot];b.firstElementChild.parentElement=b;
  for(const f of data){new E(f.key+'-'+slot).textContent=f.key+'-image'+slot}
 }
 const ctx={Option:E,Blob,window:{innerWidth:width,addEventListener:(k,v)=>handlers[k]=v},document:{
  getElementById:id=>{if(!map[id])throw Error('Missing id '+id);return map[id]},
  querySelectorAll:()=>boxes,createElement:()=>new E(),body:new E(),addEventListener:(k,v)=>handlers[k]=v,execCommand:()=>{copied=true;return true}
 },localStorage:{getItem:k=>storage[k],setItem:(k,v)=>{if(blocked)throw Error('No storage');storage[k]=v}},
 URL:{createObjectURL:blob=>{downloaded=blob;return 'blob:dummy'},revokeObjectURL:()=>{}},setTimeout:()=>{}};
 vm.runInNewContext(script,ctx);
 handlers.DOMContentLoaded();
 return {m:map,c:id=>map[id].click(),boxes,handlers,copy:()=>copied,download:()=>downloaded};
}
(async()=>{
 let {m,c,boxes,handlers,copy,download}=run(390);
 assert.equal(m.progress.textContent,'0 / 32');
 assert.equal(m.img1.src,'frame0-image1');
 assert(m.panels.solo&&m.w1.active);
 assert(m['star-2'].disabled);
 c('see2');assert(m.w2.active);
 c('focus');assert.equal(m.factor.textContent,'4,0×');
 c('see1');assert.equal(m.img1.style.transform,m.img2.style.transform);
 c('all');assert(!m.panels.solo);
 c('fit');assert.equal(m.factor.textContent,'1,0×');
 const box=boxes[0],pt=(i,x,y,type)=>({pointerId:i,clientX:x,clientY:y,type,pointerType:'touch'});
 box.onpointerdown(pt(1,80,150));box.onpointerdown(pt(2,120,150));
 box.onpointermove(pt(2,160,150));assert.equal(m.factor.textContent,'2,0×');
 box.onpointerup(pt(2,160,150,'pointerup'));
 const transform=m.img2.style.transform;
 box.onpointermove(pt(1,51,150));assert.notEqual(transform,m.img1.style.transform);
 assert.equal(m.img1.style.transform,m.img2.style.transform);
 box.onpointerup(pt(1,51,150,'pointerup'));
 c('pixels');assert.equal(+parseFloat(m.img1.style.width).toFixed(2),2048);
 c('vote-tie');assert(m['star-2'].disabled);c('copy');assert.match(m.exported.value,/Pari/);c('vote-1');c('star-2');m.memo.oninput({target:{value:'nota di prova'}});
 c('skip');assert.equal(m.which.value,1);
 c('vote-none');assert(m['star-1'].disabled);
 c('skip');c('skip');assert.equal(m.which.value,3);
 c('vote-2');c('star-1');c('vote-2');assert(m['star-1'].disabled);
 c('vote-2');c('copy');assert(copy());
 assert.equal(m.exported.value,'Skycrome Vespera 02 · simulated\nframe0.TIF field0 — 1 con le stelle di 2 · nota di prova\nframe1.TIF field1 — Nessuna\nframe3.TIF field3 — 2');
 c('export');
 const pack=JSON.parse(await download().text());
 assert.equal(pack.answers.length,3);assert.equal(pack.batch,batch);assert.equal(pack.schema,'skycrome-blind-v1');
 assert.equal(pack.answers[0].stars,'2');assert.equal(pack.answers[0].choice,'1');
 assert.equal(pack.answers[1].stars,null);assert.equal(pack.answers[2].stars,null);
 let more=run(1400);assert(!more.m.panels.solo);assert.equal(more.m.which.value,2);
 more.m.which.onchange({target:{value:'0'}});assert.equal(more.m.memo.value,'nota di prova');assert.equal(more.m['star-2']['aria-pressed'],'true');
 more.c('pending');assert.equal(more.m.which.value,2);
 for(let i=0;i<29;i++){more.c('vote-1');more.c('skip')}
 assert.equal(more.m.progress.textContent,'32 / 32');assert(more.copy());assert(more.m.pending.disabled);
 let denied=run(320,true);assert.match(denied.m.status.textContent,/non disponibile/);denied.c('copy');assert(denied.copy());
 console.log('OK: 32-row synthetic blind vote session, mobile and desktop simulated DOM. Mixed votes, none, undo, skips, notes, reload, unavailable storage, JSON, copy, synchronized pan, pinch and pixel zoom.');
})().catch(err=>{console.error(err);process.exitCode=1});
