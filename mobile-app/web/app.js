/* Skycrome · local workspace. No remote fonts, frameworks or data requests. */
(() => {
'use strict';
const i18n=window.SkyI18n, tr=i18n.t;
const $=id=>document.getElementById(id);
const all=s=>Array.from(document.querySelectorAll(s));
const clone=obj=>JSON.parse(JSON.stringify(obj));
const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const glyphs={
 folder:'M3 19V5h6l2 3h10v11z M3 11h18',export:'M12 15V3m-4 4 4-4 4 4 M5 12H3v9h18v-9h-2',
 more:'M5 12h.2M12 12h.2M19 12h.2',split:'M12 3v18 M8 5H3v14h5 M16 5h5v14h-5 M6 8v8',
 expand:'M9 4H4v5 M15 4h5v5 M4 15v5h5 M20 15v5h-5',shrink:'M4 9h5V4 M20 9h-5V4 M9 20v-5H4 M15 20v-5h5',
 plus:'M12 5v14M5 12h14',minus:'M5 12h14',arrows:'m8 8-4 4 4 4M16 8l4 4-4 4',
 sun:'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0 M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5',
 color:'M17 8a5 5 0 1 1-10 0 5 5 0 1 1 10 0 M12 15a5 5 0 1 1-10 0 5 5 0 1 1 10 0 M22 15a5 5 0 1 1-10 0 5 5 0 1 1 10 0',
 curve:'M3 3v18h18M6 17c10 0 2-12 14-12M13 11h.3',
 detail:'m3 12 9-9 9 9-9 9z M12 7v10M9 10v4m6-4v4',
 star:'m10 3 2.4 6.6L19 12l-6.6 2.4L10 21l-2.4-6.6L1 12l6.6-2.4z M19 2v6m-3-3h6M19 17v4m-2-2h4',
 magic:'M3 18 15 6l3 3L6 21z M12 9l3 3M5 3v4M3 5h4M19 14v6m-3-3h6M19 2v3m-1.5-1.5h3',
 bookmark:'M6 3h12v18l-6-4-6 4z',undo:'M9 5 3 11l6 6 M3 11h10q8 0 8 8',redo:'m15 5 6 6-6 6 M21 11H11q-8 0-8 8',
 reset:'M4 10a8.5 8.5 0 1 1 1 7 M4 4v6h6',down:'m6 9 6 6 6-6',
 info:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 11v5m0-9v.4',
 x:'M6 6l12 12M18 6 6 18',right:'m9 6 6 6-6 6',
 image:'M3 4h18v16H3z M3 17l5-6 4 4 3-3 6 6M16 8h.1',
 book:'M4 3h16v18H4z M8 8h8m-8 4h8m-8 4h5',
 moon:'M19 15A9 9 0 0 1 9 3a9.5 9.5 0 1 0 11 12z',file:'M5 2h10l4 4v16H5z M14 2v6h5 M9 12h6m-6 4h5',
 history:'M3 10a9 9 0 1 1 1 7 M3 4v6h6 M12 7v5l3 2',download:'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5',
 save:'M5 3h12l4 4v14H3V3z M8 3v6h8V3 M7 21v-7h10v7',
 mark:'M20 6 9 17l-5-5',trash:'M3 6h18 M9 6V3h6v3m-10 0 1 15h12l1-15 M10 10v7m4-7v7'
};
function icon(key){
 const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
 svg.setAttribute('class','ico');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');
 const path=document.createElementNS(svg.namespaceURI,'path');path.setAttribute('d',glyphs[key]);svg.append(path);
 if(key==='more')path.setAttribute('stroke-width','3.7');
 return svg;
}
// Capture only authored labels. Never translate file names, user input, or recipe IDs.
const labels=all('[data-tr]').map(node=>[node.firstChild,node.textContent]);
const aria=all('[aria-label]').map(node=>[node,node.getAttribute('aria-label')]);
const alt=all('img[alt][id]').map(node=>[node.id,node.alt]);
function expandLabel(){
 const button=$('expand');
 button.title=tr(document.body.classList.contains('wide')?'Esci da schermo intero':'Schermo intero');
 button.setAttribute('aria-label',button.title);
}
function translateShell(){
 document.documentElement.lang=i18n.language;
 for(const [text,source] of labels)text.nodeValue=tr(source);
 for(const [node,source] of aria){
  node.setAttribute('aria-label',tr(source));
  if(node.tagName==='BUTTON')node.title=tr(source);
 }
 // Layer images can have been replaced with a newly decoded photo.
 for(const [id,source] of alt)$(id).alt=tr(source);
 expandLabel();
}
translateShell();
all('[data-i]').forEach(x=>x.prepend(icon(x.dataset.i)));
function el(tag,txt='',cls=''){const e=document.createElement(tag);e.className=cls;e.textContent=txt;return e}
function pressed(node,value){node.setAttribute('aria-pressed',String(!!value))}
function bind(node,fn){node.addEventListener('click',()=>guard(fn));return node}
function guard(fn){return Promise.resolve().then(fn).catch(failure)}
function on(id,fn){return bind($(id),fn)}
let msgTimer;
function notify(s){
 const t=$('toast');clearTimeout(msgTimer);t.textContent=tr(s);t.hidden=false;
 ($('sheet').open?$('content'):document.body).append(t);
 msgTimer=setTimeout(()=>{t.hidden=true;document.body.append(t)},4600);
}
function failure(err){console.warn(err);notify(err.message||String(err))}
// Bound a single loopback exchange, including the response body. The engine
// runs asynchronously. A picker, a large upload and an export have no job timer.
async function bounded(work,ms,controller=new AbortController()){
 let timer;
 const deadline=new Promise((_,reject)=>{
  timer=setTimeout(()=>{
   const error=Error('Il motore non risponde.');
   error.name='TimeoutError';reject(error);controller.abort();
  },ms);
 });
 try{return await Promise.race([work(controller.signal),deadline])}
 catch(error){controller.abort();throw error}
 finally{clearTimeout(timer)}
}
async function api(action,data={},binary=null,signal=undefined){
 if(!signal&&!binary){
  return bounded(s=>api(action,data,null,s),action==='ui'?3000:10000);
 }
 const reply=await fetch('api/'+action,{method:'POST',headers:{'Content-Type':binary?'application/octet-stream':'application/json'},body:binary||JSON.stringify(data),cache:'no-store',signal});
 const out=await reply.json();
 if(!reply.ok)throw Error(out.error||'Il motore non risponde.');
 return out;
}
function uiEvent(event,seq=accepted?.seq||0){
 // Diagnostic messages never go through the edit queue or block drawing.
 api('ui',{event,seq}).catch(()=>{});
}
const imgURL=key=>'media/'+encodeURIComponent(key);
const layerURL=(media,name)=>imgURL(media[name])+
 (name==='map'&&i18n.language!=='it'?'?lang='+encodeURIComponent(i18n.language):'');
const getImage=(src,signal)=>new Promise((resolve,reject)=>{
 const im=new Image();
 const clear=()=>{im.onload=im.onerror=null;signal.removeEventListener('abort',cancel)};
 const cancel=()=>{clear();im.removeAttribute('src');reject(Error('Livello non disponibile. Riprova.'))};
 im.onload=()=>{clear();resolve(im)};
 im.onerror=cancel;
 if(signal.aborted)return cancel();
 signal.addEventListener('abort',cancel,{once:true});
 im.src=src;
});
// Keep only reduced copies of the levels in the graphics pipeline.
// They remain available at full size for inspection and export.
async function level(key,desc,signal){
 const url=imgURL(key);
 if(!window.createImageBitmap)return getImage(url,signal);
 const response=await fetch(url,{cache:'no-store',signal});
 if(!response.ok)throw Error('Livello non disponibile.');
 const blob=await response.blob();
 const scale=Math.min(1,Math.min(1024,Math.max(512,Math.round(innerWidth*1.35)))/Math.max(desc.width,desc.height));
 try{
  return await createImageBitmap(blob,{resizeWidth:Math.round(desc.width*scale),
     resizeHeight:Math.round(desc.height*scale),resizeQuality:'medium'});
 }catch(e){return getImage(url,signal)}
}
const displayNames={NGC2174:'Testa di Scimmia',NGC2264:'Nebulosa Cono',IC443:'Nebulosa Medusa',
 M16:'Aquila',M33:'Triangolo',M31:'Andromeda',M45:'Pleiadi',M42:'Orione',IC2177:'Gabbiano'};
const labelKey=s=>(s||'').replace(/^(NGC|IC)(\d)/,'$1 $2');
const nameOf=s=>labelKey(s)+(displayNames[s]?' · '+tr(displayNames[s]):'');
const decimal=(n,digits)=>Number(n).toLocaleString(i18n.language,
 {minimumFractionDigits:digits,maximumFractionDigits:digits,useGrouping:false});
const sec=n=>decimal(n,1)+' s';
let abortDecode=null;
const body=document.body;
let frame=null,desc=null,recipe=null,accepted=null,images=null,tab='light',layer='final',demo=false;
let engine=null,split=null,zoom=1,pan={x:0,y:0},fitW=1,fitH=1,hasNative=false,raf=0;
let epoch=0,timer=0,dirty=false,base=null,back=[],forward=[],locked=false;
let pendingCommit=false,needsSync=false;
let side=2048, chosenOutputs={};
try{side=localStorage.getItem('side')==='1280'?1280:2048}catch(_){}
function keyFor(){return {frame,recipe:clone(recipe)}}
function scaleLabel(){return desc?(desc.scale!=null?decimal(desc.scale,2)+'″/px':'') : ''}
let currentStatus=null;
function status(message,stage='ready',stamp=''){
 currentStatus=[message,stage,stamp];
 $('status').dataset.stage=stage;
 $('message').textContent=tr(message);
 $('stamp').textContent=typeof stamp==='number'?sec(stamp):tr(stamp);
}
function readyStatus(){
 if(!accepted){
  $('controlPane').replaceChildren(el('div',tr('Tocca Apri per scegliere una foto o l’esempio.'),'waiting'));
  status('In attesa di una foto');return;
 }
 status((dirty?'Anteprima rapida':accepted?.cached?'Esempio pronto':'Sviluppo completato'),
        dirty?'preview':'ready',dirty?'In modifica':accepted?.cached?'Locale':accepted?accepted.seconds:'');
}
function historyButtons(){
 $('undo').disabled=locked||!back.length;$('redo').disabled=locked||!forward.length;
 for(const id of ['profile','presets','save','reset','inspect','split'])$(id).disabled=locked||!desc;
 $('map').disabled=!desc?.solved;
 $('open').disabled=locked;
 $('controlPane').inert=locked;
}
function lock(v){locked=v;historyButtons()}
function currentDefaults(){return recipe.module?desc.module_options[recipe.profile][recipe.module]:desc.profiles[recipe.profile]}
function showEditor(reset=false){
 if(!desc)return;
 const module=recipe.module,profile=recipe.profile;
 $('profName').textContent=recipe.refine?'Vespera · '+recipe.refine:module?tr(module):tr(profile).split(' / ')[0];
 $('profile').title=tr('Profilo')+' · '+tr(profile)+(module?' · '+tr(module):'');
 controls.show(tab,recipe,module?desc.module_fields[profile][module]:desc.fields[profile],currentDefaults(),reset);
 historyButtons();
}
function updateLabels(){
 $('object').textContent=labelKey(desc.target)||desc.name;
 $('objectName').textContent=tr(displayNames[desc.target]||'');
 $('objectName').hidden=!displayNames[desc.target];$('demo').hidden=!demo;
 const format=tr('{format} {bits} bit',{format:desc.format,bits:desc.bits});
 $('mediaInfo').textContent=[desc.name,format,desc.linear?tr('Lineare'):tr('Sviluppata'),desc.mosaic?tr('Mosaico'):''].filter(Boolean).join('   ·   ');
 $('dimensions').textContent=[originalSize()&&tr('Anteprima'),pixels(desc.width,desc.height),scaleLabel()].filter(Boolean).join('   ·   ');
}
function buildPreview(){
 try{return new SkyPreview($('photo'))}
 catch(error){
  console.warn(tr('WebGL non disponibile. Attivo Canvas 2D.'),error);
  const c=el('canvas');c.id='photo';c.hidden=true;$('photo').replaceWith(c);
  c.getContext('2d');return new SkyPreview(c);
 }
}
function previewFailed(error){
 console.warn(error);uiEvent('preview-off');
 try{engine?.destroy()}catch(_){}
 engine=null;
}
$('photo').addEventListener('webglcontextlost',()=>{
 uiEvent('preview-off');redraw();
});
$('photo').addEventListener('webglcontextrestored',()=>redraw());
// Reuse the decoded PNG nodes. Loopback deliberately sends no-store headers.
// One full-size image is decoded on demand for each layer that is inspected.
function mount(id,node){
 const prev=$(id);
 if(prev===node)return;
 node.id=id;node.alt=prev.alt;node.hidden=false;prev.removeAttribute('id');
 prev.replaceWith(node);
}
function release(pool,keep){
 if(pool)for(const im of Object.values(pool)){
  if(im && !im.isConnected && im!==keep){
   if(im.close)im.close();else im.removeAttribute('src');
  }
 }
}
function full(name){
 const key=name+'Node';
 const im=images[name];
 if(im instanceof HTMLImageElement)return im;
 if(!images[key]){
  images[key]=new Image();images[key].src=layerURL(accepted.media,name);
 }else if(name==='map'&&images[key].getAttribute('src')!==layerURL(accepted.media,name)){
  // A language switch invalidates map annotations only, never the processed pixels.
  images[key].src=layerURL(accepted.media,name);
 }
 return images[key];
}
function draw(){
 if(!images)return;
 let live=dirty&&layer!=='map'&&!!engine&&!engine.suspended;
 if(live){
  try{engine.draw(recipe.options,layer,null)}
  catch(error){live=false;previewFailed(error)}
 }
 if(!live){
  mount('exact',full(layer));
 }
 $('photo').hidden=!live;$('exact').hidden=live;$('cover').hidden=true;
 if(split!==null){
  mount('before',full('original'));
  $('before').style.clipPath='inset(0 '+(100-100*split)+'% 0 0)';
 }
 $('before').hidden=$('divider').hidden=$('leftTag').hidden=$('rightTag').hidden=split==null;
 if(split!=null){$('divider').style.left=(100*split)+'%';$('divider').firstElementChild.style.transform='scale('+(1/zoom)+')'}
}
function redraw(){
 if(raf)return;
 raf=requestAnimationFrame(()=>{raf=0;draw()});
}
function histogram(){
 if(!images||!$('histogram').offsetWidth)return;
 const h=$('hist'),ctx=h.getContext('2d'),w=h.width,t=h.height;
 const sample=el('canvas');sample.width=360;sample.height=196;
 const s=sample.getContext('2d');s.drawImage(images[layer]||images.final,0,0,360,196);
 const values=s.getImageData(0,0,360,196).data;sample.width=sample.height=1;
 ctx.clearRect(0,0,w,t);ctx.strokeStyle='#233749';ctx.lineWidth=1;
 for(let i=1;i<8;i++){const x=w*i/8;ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,t);ctx.stroke()}
 ctx.globalCompositeOperation='screen';
 for(let i=0;i<3;i++){
  const bins=new Uint32Array(256);for(let j=i;j<values.length;j+=4)bins[values[j]]++;
  const col=['#fd697c','#57c8ad','#689bfe'][i];ctx.beginPath();ctx.moveTo(0,t);
  const high=Math.log(1+Math.max(...bins));
  bins.forEach((v,j)=>ctx.lineTo(j*w/255,t-3-(t-10)*Math.log(1+v)/high));
  ctx.lineWidth=1.5;ctx.strokeStyle=col;ctx.stroke();ctx.lineTo(w,t);ctx.closePath();ctx.fillStyle=col+'42';ctx.fill();
 }
 ctx.globalCompositeOperation='source-over';
}
function displayLayer(next){
 if(next==='map'&&!desc?.solved)return;
 layer=next;all('[data-layer]').forEach(x=>pressed(x,x.dataset.layer===layer));
 updateLayerLabel();
 if(layer==='map'&&split!=null)compare(false);
 draw();histogram();
}
function updateLayerLabel(){
 const labels={final:'Immagine elaborata',diffuse:'Segnale diffuso',stars:'Solo stelle',map:'Mappa stellare locale'};
 $('exact').alt=tr(labels[layer]);
 $('photo').setAttribute('aria-label',$('exact').alt);
}
function compare(enabled){
 if(enabled && layer==='map')displayLayer('final');
 split=enabled?.5:null;pressed($('split'),enabled);draw();
}
function position(){
 const v=$('viewport'),p=$('picture');
 const xlim=Math.max(0,(fitW*zoom-v.clientWidth)/2),ylim=Math.max(0,(fitH*zoom-v.clientHeight)/2);
 pan.x=Math.max(-xlim,Math.min(xlim,pan.x));pan.y=Math.max(-ylim,Math.min(ylim,pan.y));
 p.style.transform='translate('+pan.x+'px,'+pan.y+'px) scale('+zoom+')';
 $('zoom').textContent=zoom<=1?tr('Adatta'):Math.round(fitW*zoom*100/(desc?.width||fitW))+'%';
 if(split!==null)$('divider').firstElementChild.style.transform='scale('+(1/zoom)+')';
}
function resize(){
 const box=$('viewport'),r=desc?desc.width/desc.height:16/9;
 fitW=Math.min(box.clientWidth,box.clientHeight*r);fitH=fitW/r;
 $('picture').style.width=fitW+'px';$('picture').style.height=fitH+'px';position();
}
function magnify(z,cx=0,cy=0){
 const old=zoom;zoom=Math.max(1,Math.min(12,z));
 pan.x=cx-(cx-pan.x)*zoom/old;pan.y=cy-(cy-pan.y)*zoom/old;position();
}
const viewport=$('viewport'),pointers=new Map();
let slide=false,startZoom=1,startDistance=0,origin={},lastTap=0;
function point(e){return {x:e.clientX,y:e.clientY}}
function pinch(){const [a,b]=Array.from(pointers.values());return Math.hypot(a.x-b.x,a.y-b.y)}
function splitAt(e){const rect=$('picture').getBoundingClientRect();split=Math.max(.02,Math.min(.98,(e.clientX-rect.left)/rect.width));redraw()}
viewport.onpointerdown=e=>{
 if(!images||e.target.closest('button, #loading'))return;
 viewport.setPointerCapture(e.pointerId);pointers.set(e.pointerId,point(e));
 slide=pointers.size===1&&split!==null;
 origin={...point(e),t:performance.now()};
 if(pointers.size===2){startZoom=zoom;startDistance=Math.max(1,pinch());origin.t=0}
 if(slide)splitAt(e);
};
viewport.onpointermove=e=>{
 const before=pointers.get(e.pointerId);if(!before)return;pointers.set(e.pointerId,point(e));
 if(pointers.size===2){magnify(startZoom*pinch()/startDistance);return}
 if(slide){splitAt(e);return}
 pan.x+=e.clientX-before.x;pan.y+=e.clientY-before.y;position();
};
viewport.onpointercancel=viewport.onlostpointercapture=e=>pointers.delete(e.pointerId);
viewport.onpointerup=e=>{
 if(!pointers.delete(e.pointerId))return;
 const now=performance.now();
 if(!slide&&origin.t&&now-origin.t<250&&Math.hypot(origin.x-e.clientX,origin.y-e.clientY)<8){
  if(now-lastTap<320&&lastTap){magnify(zoom>1?1:2.5);lastTap=0}else lastTap=now;
 }
};
viewport.addEventListener('wheel',e=>{
 e.preventDefault();const r=viewport.getBoundingClientRect();
 magnify(zoom*Math.exp(-e.deltaY*.002),e.clientX-r.left-r.width/2,e.clientY-r.top-r.height/2);
},{passive:false});
new ResizeObserver(resize).observe(viewport);
window.addEventListener('resize',histogram);
on('zoom',()=>magnify(zoom>1?1:Math.max(1,(desc?.width||fitW)/fitW)));
on('plus',()=>magnify(zoom*1.5));on('minus',()=>magnify(zoom/1.5));
on('split',()=>compare(split===null));
on('expand',()=>{
 const wide=body.classList.toggle('wide');pressed($('expand'),wide);$('expand').replaceChildren(icon(wide?'shrink':'expand'));
 expandLabel();resize();histogram();
});
all('[data-layer]').forEach(x=>bind(x,()=>displayLayer(x.dataset.layer)));
all('[data-tab]').forEach(x=>bind(x,()=>{
 tab=x.dataset.tab;all('[data-tab]').forEach(y=>pressed(y,y===x));showEditor();
}));
function setEditorState(fresh){
 dirty=false;pendingCommit=false;needsSync=false;endOpening();
 if(fresh){
  back=[];forward=[];zoom=1;pan={x:0,y:0};split=null;layer='final';
  pressed($('split'),false);chosenOutputs=hasNative ? {} : {...desc.outputs};
  updateLabels();showEditor(true);resize();
 }
 base=clone(recipe);lock(false);displayLayer(layer);readyStatus();
 body.dataset.revision=accepted.seq;body.dataset.ready='true';
 uiEvent('ready');
}
// Decode into a separate pool. If a gesture supersedes this revision, close
// even those ImageBitmaps whose native decode completes after cancellation.
async function decodeLayers(r,d,reuse,fresh,token){
 abortDecode?.abort();
 const controller=abortDecode=new AbortController();
 const pool={};
 try{
  await bounded(async signal=>{
   const current=fresh || (layer==='map'&&!r.media.map)?'final':layer;
   await Promise.all(['final','diffuse','stars','original'].map(async name=>{
    if(name==='original'&&reuse){pool.original=reuse;return}
    const im=await level(r.media[name],d,signal);
    if(signal.aborted||token!==epoch){release({im});return}
    pool[name]=im;
   }));
   if(!signal.aborted&&token===epoch&&!(pool.final instanceof HTMLImageElement)){
    pool[current+'Node']=await getImage(layerURL(r.media,current),signal);
   }
  },15000,controller);
  return pool;
 }catch(error){release(pool,reuse);throw error}
 finally{if(controller===abortDecode)abortDecode=null}
}
function onlyGreenChanged(a,b){
 const normalize=r=>{
  const c=clone(r),o=c.options;
  if(o.advanced){
   delete o.advanced.suppress_green;
   if(!Object.keys(o.advanced).length)delete o.advanced;
  }
  return c;
 };
 return (a.options.advanced?.suppress_green||0)!==(b.options.advanced?.suppress_green||0)
    && eq(normalize(a),normalize(b));
}
async function install(r,token,fresh,isDemo){
 fresh=fresh||r.frame!==frame;
 const rec=r.recipe;
 const d=fresh?await api('describe',{frame:r.frame,linear:rec.linear,mosaic:rec.mosaic}):desc;
 if(token!==epoch)return;
 const reuse=(!fresh && rec.linear===accepted.recipe.linear)?images.original:null;
 const nextImages=await decodeLayers(r,d,reuse,fresh,token);
 if(token!==epoch){release(nextImages,reuse);return}
 const previous=images;
 try{
  if(!engine)engine=buildPreview();
  engine.setImages(nextImages,rec.options,!fresh&&onlyGreenChanged(accepted.recipe,rec));
 }catch(error){previewFailed(error)}
 images=nextImages;accepted=r;frame=r.frame;desc=d;demo=isDemo;
 // Keep the same object bound to the controls after a completed edit.
 if(fresh)recipe=clone(rec);
 if(reuse&&previous.originalNode){
  nextImages.originalNode=previous.originalNode;delete previous.originalNode;
 }
 if(!reuse&&previous&&$('before').hasAttribute('src')){
  const empty=new Image();mount('before',empty);empty.hidden=true;
 }
 setEditorState(fresh);
 release(previous,reuse);
}
async function watch(seq,token,fresh=false){
 while(token===epoch){
  const s=await api('state',{},null,opening?.controller.signal);
  if(token!==epoch)return;
  if(s.seq>seq){
   // A previous view may have been restored after an external cancellation.
   if(!fresh&&!(exportSeq===seq&&s.kind==='cancel'))return;
   seq=s.seq;
  }
  if(s.seq<seq){await sleep(80);continue}
  if(s.error)throw Error(s.error);
  if(s.busy){
   status(s.message,'work',s.kind==='render'?'Anteprima':'');
   if(s.cancellable&&(s.kind==='export'||s.kind==='online')){
    if(exportSeq!==seq){
     exportSeq=seq;
     $('cancel').disabled=false;
     $('cancel').title=tr('Annulla esportazione');
     $('cancel').setAttribute('aria-label',$('cancel').title);
     $('pickerHint').hidden=true;$('loading').hidden=false;
    }
    $('loadText').textContent=tr(s.message);
   }else endExport();
   if(fresh){
    $('loadText').textContent=tr(s.message);
    const choosing=s.message.startsWith('Scegli l’immagine in ');
    $('pickerHint').hidden=!choosing || !opening || performance.now()-opening.start<4200;
   }
   await sleep(175);continue;
  }
  endExport();
  if(s.kind==='cancel'){
   endOpening();lock(false);
   if(s.result&&s.frame!==frame)await install(s.result,token,true,s.demo);
   else if(dirty)queueRender();else readyStatus();
   return;
  }
  if(s.saved||s.kind==='share'||s.kind==='export'||s.kind==='online'){
   lock(false);status(s.message,'ready');
   if(s.saved)products(s.saved,true);else notify(s.message);
   if(dirty)queueRender();return;
  }
  if(s.result?.seq===seq)await install(s.result,token,fresh,s.demo);
  return;
 }
}
// Export cancellation is scoped to the current job. Keep watching until the
// server acknowledges cancellation or completes an already committed save.
let exportSeq=null;
function endExport(){
 if(exportSeq===null)return;
 exportSeq=null;$('loading').hidden=true;$('cancel').disabled=false;
 $('cancel').title=tr('Annulla apertura');
 $('cancel').setAttribute('aria-label',$('cancel').title);
}
async function cancelExport(){
 const seq=exportSeq;
 if(seq===null||$('cancel').disabled)return;
 $('cancel').disabled=true;
 try{await api('cancel',{seq})}
 finally{if(seq===exportSeq)$('cancel').disabled=false}
}
let serial=Promise.resolve(),opening=null;
function newOpening(ticket){
 const id=ticket||Array.from(crypto.getRandomValues(new Uint8Array(12)),v=>v.toString(16).padStart(2,'0')).join('');
 opening={ticket:id,controller:new AbortController(),start:performance.now()};
 $('loading').hidden=false;$('pickerHint').hidden=true;
 $('loadText').textContent=tr('Apertura…');$('cancel').disabled=false;
 return opening;
}
function endOpening(){
 opening=null;$('loading').hidden=true;$('pickerHint').hidden=true;
}
async function syncFrame(token,signal){
 const s=await api('state',{},null,signal);
 if(token!==epoch)return;
 if(s.result && s.frame!==frame)await install(s.result,token,true,s.demo);
 else if(dirty)queueRender();
}
function cancelOpening(){
 if(!opening)return;
 // Never wait on a POST, a poll, a picker or even its cancellation to remove the overlay.
 const pending=opening,token=++epoch;
 pending.controller.abort();
 endOpening();lock(false);readyStatus();
 serial=Promise.resolve();
 // A ticket scopes cancellation to this opening, even if a new one has started.
 // A late tap after an atomic commit must install the new, coherent revision.
 const ctrl=new AbortController();
 const limit=setTimeout(()=>ctrl.abort(),4500);
 api('cancel',{ticket:pending.ticket},null,ctrl.signal).then(()=>{
  if(token===epoch)return syncFrame(token,ctrl.signal);
 }).catch(()=>{
  if(token!==epoch)return;
  if(dirty)queueRender();
  notify('Apertura interrotta. Verifica lo stato del motore in Diagnostica.');
 }).finally(()=>clearTimeout(limit));
}
function launch(action,payload={},binary=null,fresh=false){
 clearTimeout(timer);pendingCommit=false;abortDecode?.abort();
 const token=++epoch;
 if(action==='render')needsSync=true;
 else lock(true);
 const loadRequest=fresh?newOpening():null;
 if(fresh){
  if(binary)action+='&ticket='+loadRequest.ticket;
  else payload={...payload,ticket:loadRequest.ticket};
 }
 status(fresh?'Lettura della foto…':'Calcolo in corso…','work',dirty?'Anteprima':'');
 // Only submission order is serialized. Polling, dragging and drawing never wait
 // for the heavy Python worker. An obsolete HTTP response cannot overwrite a draft.
 serial=serial.then(()=>token===epoch?api(action,payload,binary,loadRequest?.controller.signal):null).catch(err=>{
  if(token===epoch)handleError(err,fresh);
  return null;
 });
 return serial.then(reply=>{
  if(!reply||token!==epoch)return;
  return watch(reply.seq,token,fresh);
 }).catch(err=>{if(token===epoch)handleError(err,fresh)});
}
function handleError(err,fresh){
 uiEvent(err.name==='TimeoutError'?'timeout':'error');
 endExport();
 if(opening)cancelOpening();
 lock(false);status(err.message,'error','Riprova');failure(err);
 // A tap on an editing control may have overtaken the last acknowledgement.
 // Never replay that edit on a different image.
 if(err.message==='La foto è cambiata. Riapri la vista.')guard(()=>syncFrame(epoch));
 if(!accepted&&fresh)body.dataset.ready='error';
}
function queueRender(){
 clearTimeout(timer);pendingCommit=false;
 const token=++epoch;
 // If another recipe was actually submitted, re-pin the displayed revision
 // on the server even when the user's last gesture returned to its value.
 if(!needsSync&&accepted?.frame===frame&&eq(accepted.recipe,recipe)){
  dirty=false;readyStatus();redraw();uiEvent('unchanged');return;
 }
 timer=setTimeout(()=>{if(token===epoch&&recipe)launch('render',keyFor())},220);
}
function input(){
 if(locked||!recipe)return;
 const token=++epoch;clearTimeout(timer);abortDecode?.abort();
 pendingCommit=true;
 // Even if iOS interrupts the gesture without any terminal DOM event,
 // keep the last valid value. A normal release replaces this timer.
 timer=setTimeout(()=>{
  if(token===epoch&&pendingCommit&&!locked){uiEvent('idle-commit');commit()}
 },520);
 dirty=true;if(layer==='map')displayLayer('final');
 status('Anteprima rapida','preview','In modifica');redraw();
}
function commit(){
 if(locked||!recipe||!pendingCommit)return;
 if(!eq(base,recipe)){
  back.push(base);if(back.length>45)back.shift();
  forward=[];base=clone(recipe);
 }
 historyButtons();
 // Even if restored to the visible revision, supersede any in-flight recipe.
 queueRender();
}
const controls=new SkyControls($('controlPane'),{input,commit});
async function restore(from,to){
 if(!from.length||locked)return;
 const next=from[from.length-1];
 let d=desc;
 if(next.linear!==recipe.linear||next.mosaic!==recipe.mosaic){
  const source=frame,original=recipe,previous=desc;
  d=await api('describe',{frame,linear:next.linear,mosaic:next.mosaic});
  if(locked||frame!==source||recipe!==original||desc!==previous||from[from.length-1]!==next)return;
 }
 to.push(clone(recipe));recipe=from.pop();base=clone(recipe);desc=d;updateLabels();showEditor();
 input();queueRender();historyButtons();
}
on('undo',()=>restore(back,forward));on('redo',()=>restore(forward,back));
function unrefined(next){delete next.refine;return next}
function revise(next,description=desc){
 recipe=next;desc=description;updateLabels();showEditor();input();commit();close();
}
on('reset',()=>{if(recipe)revise(unrefined({...recipe,options:clone(currentDefaults())}))});
$('cancel').addEventListener('click',()=>{
 if(exportSeq===null)cancelOpening();else guard(cancelExport);
});
function load(source,file=null){
 close();
 if(file){
  const suffix={'image/jpeg':'.jpg','image/png':'.png','image/webp':'.webp',
                'image/heic':'.heic','image/heif':'.heif','image/tiff':'.tif'}[file.type];
  const name=suffix&&!file.name.includes('.')?(file.name||'Foto')+suffix:file.name;
  return launch('upload?name='+encodeURIComponent(name)+'&side='+side,{},file,true);
 }
 return launch(source==='demo'?'demo':'pick',{source,side:source==='demo'?2048:side},null,true);
}

// Panels share one dialog so a native picker never overlaps a second web dialog.
const modal=$('sheet'),toast=$('toast');
function clearToast(){clearTimeout(msgTimer);toast.hidden=true;body.append(toast)}
function close(){
 clearToast();if(modal.open)modal.close();$('content').replaceChildren();
}
function sheet(title,...items){
 clearToast();$('sheetTitle').textContent=title;
 $('content').replaceChildren(...items.filter(Boolean));
 if(!modal.open)modal.showModal();modal.scrollTop=0;
}
on('close',close);
modal.addEventListener('cancel',e=>{e.preventDefault();close()});
modal.addEventListener('click',e=>{
 if(e.target!==modal)return;
 const b=modal.getBoundingClientRect();
 if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)close();
});
function button(title,fn,cls='primary'){const b=el('button',title,cls);b.type='button';return bind(b,fn)}
function row(g,title,desc,fn){
 const b=button('',fn,'row'),s=el('span');s.append(el('span',title));
 if(desc)s.append(el('small',desc));b.append(icon(g),s,icon('right'));return b;
}
const p=t=>el('p',t),head=t=>el('h3',t);
function field(name,input){const label=el('label',name);label.append(input);return label}
function entry(value='',type='text'){
 const e=el('input');e.value=value;e.type=type;e.autocomplete='off';return e;
}
function checkbox(label,value=false){
 const box=entry('','checkbox');box.checked=!!value;
 const node=el('label','','check');node.append(box,el('span',label));return {node,box};
}
function options(pairs,selected){
 const s=el('select');for(const [v,t] of pairs)s.add(new Option(t,v));s.value=selected;return s;
}
function link(id,name,label=name){
 const a=el('a',label);a.href=imgURL(id)+'?download=1';a.download=name;a.prepend(icon('download'));return a;
}
function help(){
 sheet('Skycrome '+$('about').querySelector('span').textContent,p(tr('Apri uno stack da File o Foto. Tocca il nome del campo per controllare il riconoscimento e il tipo di immagine.')),
 hasNative&&p(tr('Foto avvia il caricamento solo dopo la scelta. Se un pannello di Pythonista sparisce, tocca Annulla e riprova con Foto o File dalla pagina.')),
 head(tr('Regolazioni')),
 p(tr('Le foto si aprono con Auto Classic. Nel profilo puoi provare Auto Adaptive per usare regolazioni suggerite da esempi simili. La percentuale misura la somiglianza con gli esempi.')),
 p(tr('Tocca il profilo per cambiarlo o per usare un solo modulo. Trascina un cursore per una simulazione immediata e tocca il numero per inserire un valore preciso.')),
 p(tr('Quando rilasci il cursore, il motore ricalcola la foto in background. Puoi continuare a modificare. Il punto verde indica il risultato definitivo. L’esportazione usa sempre il motore completo.')),
 head(tr('Esame della foto')),p(tr('Pizzica o tocca due volte per ingrandire. Usa il confronto e trascina il divisore. Tocca il livello desiderato per isolare stelle e nebulosità. La mappa è disponibile se il campo è risolto.')),
 head(tr('Archivio locale')),p(tr('Esporta prima di cambiare immagine. Attiva «Conserva una copia in archivio» per ritrovare i file e il rapporto in Skycrome. I preset restano disponibili anche nelle sessioni successive. Il diario si apre dalla barra di stato.')),
 button(tr('Torna alla foto'),close));
}
on('about',help);
function fileRow(g,title,desc,id){
 // Preserve the iOS user gesture. No await or HTTP call until a File exists.
 // The dialog stays usable even if WebKit never signals a dismissal.
 const b=el('button','','row'),s=el('span');b.type='button';
 s.append(el('span',title),el('small',desc));b.append(icon(g),s,icon('right'));
 b.addEventListener('click',()=>{
  try{$(id).click()}catch(_){notify('Selettore non disponibile. Prova un altro metodo di apertura.')}
 });
 return b;
}
on('open',()=>{
 const size=options([['2048',tr('2048 px · Più dettaglio')],['1280',tr('1280 px · Meno memoria')]],String(side));
 size.onchange=()=>{side=+size.value;try{localStorage.setItem('side',String(side))}catch(_){}};
 sheet(tr('Apri una foto'),
  hasNative?row('folder',tr('File'),tr('TIFF, FITS e originali ad alta precisione'),()=>load('file')):
            fileRow('folder',tr('File'),tr('TIFF, FITS, PNG, JPEG, WebP e formati supportati'),'files'),
  fileRow('image',tr('Foto'),tr('Scegli dalla libreria fotografica'),'photos'),
  field(tr('Lato massimo dell’anteprima di lavoro'),size),
  p(tr('Per i TIFF e i FITS usa File. Cambiando foto perderai le regolazioni non esportate.')),
  row('star',tr('Esempio incluso'),tr('NGC 2174 · Testa di Scimmia'),()=>load('demo')),
  row('history',tr('Archivio'),tr('Risultati salvati in Skycrome'),archive),
  hasNative&&head(tr('Altri metodi di apertura')),
  hasNative&&row('image',tr('Foto con Pythonista'),tr('Usa se la libreria di sistema non risponde'),()=>load('photo')),
  hasNative&&fileRow('file',tr('File dalla pagina'),tr('Selettore alternativo per file fino a 300 MiB'),'files'));
});
for(const id of ['files','photos'])$(id).onchange=e=>{
 const file=e.target.files[0];e.target.value='';
 if(file&&!locked)guard(()=>load('file',file));
};
window.addEventListener('dragover',e=>e.preventDefault());
window.addEventListener('drop',e=>{
 e.preventDefault();const file=e.dataTransfer.files[0];if(file&&!locked&&!modal.open)guard(()=>load('file',file));
});
function suggestion(){return el('p',tr('Consigliato · {profile}',{profile:tr(desc.suggested)})+'\n'+tr(desc.reason),'info')}
// Personal votes are explicit actions. Applying one can change the TIFF
// interpretation as well as the profile, so keep both in one undoable edit.
function vesperaChoice(d,refine){
 const vote=refine==='02D'?d.vespera02d:refine==='02C'?d.vespera02:d.vespera;
 if(!vote)return null;
 const rejected=!refine&&vote.kind==='rejected'&&vote.choice==='none';
 const next=vote.recipe;
 const variant={classic:'Auto Classic',A:tr('A · Naturale'),B:tr('B · Equilibrata')}[vote.choice];
 if(!rejected&&(vote.kind!=='chosen'||!variant||!next?.options||!next.profile||next.refine!==refine))return null;
 if(refine==='02D'&&vote.paired!==true)return null;
 const label=refine?'Vespera · '+refine:variant;
 let hint;
 if(refine==='02D')hint=tr('Bordi corretti e nebulosità più graduale');
 else if(refine)hint=vote.paired?tr('Fondo e soggetto · due sviluppi'):tr('Regolazioni scelte nel confronto');
 else hint=rejected?tr('Nessuna variante approvata per questa ripresa.'):tr('La tua scelta · {variant}',{variant:label});
 const source=frame,original=recipe;
 const active=()=>!locked&&frame===source&&desc===d&&recipe===original&&modal.open&&item.isConnected;
 const item=row('bookmark',refine?label:'Vespera · 01 + 02',hint,async()=>{
  if(item.disabled||!active())return;
  item.disabled=true;
  try{
   const {linear,mosaic}=next;
   const updated=linear===original.linear&&mosaic===original.mosaic?d:
     await api('describe',{frame:source,linear,mosaic});
   if(!active())return;
   if(!updated.profiles[next.profile])throw Error(tr('Profilo non disponibile per questa ripresa.'));
   revise(clone(next),updated);
   notify(tr('Scelta applicata · {variant}',{variant:label}));
  }finally{item.disabled=false}
 });
 item.id=refine?'vespera'+refine.toLowerCase():'vespera01';
 item.disabled=rejected;
 if(!rejected&&original.refine===next.refine&&(refine||vote.choice!=='classic')&&!original.module&&original.profile===next.profile&&
    original.linear===next.linear&&original.mosaic===next.mosaic&&eq(original.options,next.options)){
  item.setAttribute('aria-current','true');
  item.lastElementChild.replaceWith(icon('mark'));
 }
 return item;
}
// Adaptive suggestions are precomputed for this field and its current interpretation.
// Commit a regular, editable recipe only when requested. No mode follows the next file.
function autoChoices(d){
 const a=d.adaptive;
 const level={target:tr('Stesso soggetto'),family:tr('Stessa famiglia'),global:tr('Campi simili')}[a?.level];
 const score=a?.confidence;
 const validScore=Number.isFinite(score)&&score>=0&&score<=1;
 const proposal=a?.accepted===true&&a.reason==='matched'&&level&&validScore?a.options:null;
 const percent=validScore&&score.toLocaleString(i18n.language,{style:'percent',maximumFractionDigits:1});
 const why={
  no_model:tr('Modello assente. Usa Auto Classic.'),
  no_match:tr('Nessun esempio compatibile. Usa Auto Classic.'),
  low_confidence:percent?tr('Somiglianza {score}. Pochi esempi simili. Usa Auto Classic.',{score:percent}):
   tr('Somiglianza insufficiente. Usa Auto Classic.'),
  unsupported:tr('Tipo di immagine non supportato. Usa Auto Classic.'),
  invalid_model:tr('Modello non valido. Usa Auto Classic.'),
  unvalidated:tr('Suggerimento non ancora convalidato. Usa Auto Classic.')
 };
 const detail=proposal?(a.recovered_target?a.recovered_target+' · ':'')+level+' · '+tr('Somiglianza {score}',{score:percent}):
  (why[a?.reason]||(a?why.invalid_model:why.no_model));
 const profile=d.suggested;
 function choice(id,glyph,name,hint,settings,feedback){
  const item=row(glyph,name,hint,()=>{
   if(!settings||d!==desc){close();return}
   revise({linear:recipe.linear,mosaic:recipe.mosaic,profile,module:null,options:clone(settings)});
   notify(feedback);
  });
  item.id=id;
  item.disabled=!settings;
  if(settings&&!recipe.refine&&!recipe.module&&recipe.profile===profile&&eq(recipe.options,settings)){
   item.setAttribute('aria-current','true');
   item.lastElementChild.replaceWith(icon('mark'));
  }
  return item;
 }
 return [
  choice('autoClassic','magic','Auto Classic',tr('Usa suggerimento automatico'),
         d.profiles[profile],'Auto Classic selezionato'),
  choice('autoAdaptive','star','Auto Adaptive · beta',detail,
         proposal,'Auto Adaptive selezionato')
 ];
}
on('profile',()=>{
 const prof=options(Object.keys(desc.profiles).map(v=>[v,tr(v)]),recipe.profile);
 const mod=el('select');
 function update(){
  mod.replaceChildren(new Option(tr('Sviluppo completo'),''));
  for(const name of Object.keys(desc.module_options[prof.value]||{}))mod.add(new Option(tr(name),name));
 }
 update();mod.value=recipe.module||'';prof.onchange=update;
 function apply(profile,module){
  const o=module?desc.module_options[profile][module]:desc.profiles[profile];
  revise({linear:recipe.linear,mosaic:recipe.mosaic,profile,module,options:clone(o)});
 }
 sheet(tr('Profilo e modalità'),suggestion(),...autoChoices(desc),vesperaChoice(desc),
  vesperaChoice(desc,'02C'),vesperaChoice(desc,'02D'),
  p(tr('Ogni scelta sostituisce le regolazioni correnti. Puoi annullare la modifica.')),
  field(tr('Profilo'),prof),field(tr('Modalità'),mod),
  button(tr('Applica profilo'),()=>apply(prof.value,mod.value||null)));
});
const tri=v=>v==='auto'?null:v==='yes';
on('inspect',()=>{
 function auto(k,t,f){
  const cur=recipe[k],est=desc[k+'_estimate'];
  return options([['auto',tr('Auto')+' · '+(est==null?tr('Incerto'):est?t:f)],['yes',t],['no',f]],cur==null?'auto':cur?'yes':'no');
 }
 const lin=auto('linear',tr('Lineare'),tr('Già sviluppata')),mos=auto('mosaic',tr('Mosaico'),tr('Singolo campo'));
 const solver=desc.solved?[tr('{count} stelle',{count:desc.matches}),scaleLabel(),desc.rms_px==null?'':'RMS '+decimal(desc.rms_px,2)+' px'].filter(Boolean).join(' · '):tr('Campo non risolto nel catalogo locale');
 sheet(tr('Informazioni sul campo'),head(nameOf(desc.target)||desc.name),p(solver),p($('mediaInfo').textContent),
  originalSize()&&p(tr('TIFF originale')+' · '+pixels(...originalSize())),
  p(tr('Anteprima')+' · '+pixels(desc.width,desc.height)),
  suggestion(),field(tr('Tipo di dati'),lin),p(tr(desc.linear_reason)),field(tr('Composizione'),mos),p(tr(desc.mosaic_reason)),
  ...[...new Set([...(desc.warnings||[]),...(accepted.warnings||[])])].map(msg=>p(tr(msg))),
  button(tr('Ricalcola in automatico'),async()=>{
   const linear=tri(lin.value),mosaic=tri(mos.value),d=await api('describe',{frame,linear,mosaic});
   chosenOutputs=hasNative ? {} : {...d.outputs};
   revise({profile:d.suggested,module:null,linear,mosaic,options:clone(d.profiles[d.suggested])},d);
  }));
});
async function presets(){
 const data=await api('presets',keyFor()),tags=data.tags;
 // Only translate built-in preset hints, including those from other targets.
 // Save the original engine value when a hint remains unchanged.
 const builtins=[new Set(['Qualsiasi']),new Set(['Qualsiasi','Galassia','Nebulosa a riflessione',
  'Nebulosa a emissione','Resto di supernova','Nebulosa planetaria','Ammasso','Nebulosa oscura','Nebulosa','Mosaico'])];
 const hint=(value,index)=>builtins[index].has(value)?tr(value):value;
 function store(old=null){
  const raw=[old?.telescope||tags[0],old?.subject||tags[1]];
  const name=entry(old?.name||''),scope=entry(hint(raw[0],0)),family=entry(hint(raw[1],1));
  const tag=(input,index)=>input.value.trim()===hint(raw[index],index)?raw[index]:input.value.trim();
  sheet(old?tr('Sostituisci preset'):tr('Salva preset'),field(tr('Nome'),name),field(tr('Telescopio'),scope),field(tr('Tipo di soggetto'),family),
   old&&p(tr('Sostituirai il preset «{name}» con le regolazioni correnti.',{name:old.name})),
   button(old?tr('Conferma sostituzione'):tr('Salva'),async()=>{
    if(!name.value.trim())throw Error('Inserisci un nome.');
    await api('store',{...keyFor(),id:old?.id,confirm:!!old,name:name.value.trim(),scope:tag(scope,0),family:tag(family,1)});
    close();notify('Preset salvato');
   }),button(tr('Indietro'),presets,'box'));
 }
 function edit(old){
  const extras=checkbox(tr('Applica solo le regolazioni extra'));
  sheet(old.name,p([hint(old.telescope,0),hint(old.subject,1),old.linear?tr('Lineare'):tr('Sviluppata')].join(' · ')),extras.node,
   button(tr('Applica preset'),async()=>{
    const r=await api('apply',{...keyFor(),id:old.id,extras:extras.box.checked});
    revise(unrefined({...recipe,options:r.options}));
   }),button(tr('Sostituisci con le regolazioni attuali'),()=>store(old),'box'),
   button(tr('Elimina preset'),()=>sheet(tr('Elimina preset'),p(tr('Eliminare definitivamente «{name}»?',{name:old.name})),
    button(tr('Conferma eliminazione'),async()=>{await api('delete',{...keyFor(),id:old.id,confirm:true});await presets()},'box danger'),
    button(tr('Annulla'),presets,'box')),'danger'),button(tr('Indietro'),presets,'box'));
 }
 sheet(tr('Preset'),row('save',tr('Salva regolazioni attuali'),recipe.refine?tr('Solo regolazioni, senza fusione del cielo'):tr(recipe.module||recipe.profile),()=>store()),
  ...data.warnings.map(msg=>p(tr(msg))),...data.presets.map(o=>row('bookmark',o.name,hint(o.telescope,0)+' · '+hint(o.subject,1),()=>edit(o))),
  head(tr('Esempi di regolazione')),...desc.examples.map(target=>row('star',nameOf(target),'',async()=>{
   const r=await api('example',{...keyFor(),target});revise(unrefined({...recipe,options:r.options}));
  })));
}
on('presets',presets);
const outLabels={layers:'Diffuso e solo stelle',compare:'Confronto con l’originale',solve:'Mappa stellare locale',master:'Master FITS',png16:'PNG a 16 bit'};
function pixels(w,h){return w+' × '+h+' px'}
function originalSize(){
 const s=desc.nativeSize;
 return Array.isArray(s)&&s.length===2&&s.every(n=>Number.isSafeInteger(n)&&n>0)&&
  (s[0]>desc.width||s[1]>desc.height)?s:null;
}
function exportSheet(keep=false,fullSize=true){
 const outputs={},checks=[];
 const original=originalSize(),preview=pixels(desc.width,desc.height);
 const resolution=original&&checkbox(tr('Risoluzione del TIFF originale')+' · '+pixels(...original),fullSize);
 const heading=head(tr('PNG finale')+' · '+preview);
 if(resolution){
  resolution.box.name='native';
  resolution.box.onchange=()=>{
   heading.textContent=tr('PNG finale')+' · '+(resolution.box.checked?pixels(...original):preview);
  };
  resolution.box.onchange();
 }
 const copy=checkbox(tr('Conserva una copia in archivio'),keep);copy.box.name='archive';
 for(const [k,v] of Object.entries(outLabels)){
  if(!desc.available[k])continue;
  const c=checkbox(tr(v),chosenOutputs[k]);c.box.name=k;
  c.box.onchange=()=>{chosenOutputs[k]=c.box.checked};outputs[k]=c.box;checks.push(c.node);
 }
 const get=()=>Object.fromEntries(Object.keys(outLabels).map(k=>[k,!!outputs[k]?.checked]));
 function save(action,more={}){
  if(locked)throw Error('Attendi il completamento.');
  const payload={...keyFor(),outputs:get(),archive:copy.box.checked,...more};
  if(resolution)payload.native=resolution.box.checked;
  if(payload.destination==='photo'&&payload.outputs.master)
   throw Error('Per Foto seleziona solo PNG. Per gli altri prodotti scegli File.');
  close();return launch(action,payload);
 }
 function online(){
  const key=entry('','password'),c=checkbox(tr('Autorizzo l’invio ad Astrometry.net per questa esportazione'));
  sheet(tr('Mappa online'),p(tr('Servizio esterno facoltativo. Verranno inviati la chiave API, le dimensioni della foto e le coordinate dei centri stellari. La foto resta sul dispositivo.')),
   field(tr('Chiave API'),key),c.node,button(tr('Invia coordinate ed esporta'),()=>{
    if(!c.box.checked||!key.value.trim())throw Error('Servono la chiave e il consenso.');
    return save('online',{key:key.value.trim(),confirm:true});
   }),button(tr('Indietro'),()=>exportSheet(copy.box.checked,resolution?.box.checked),'box'));
 }
 sheet(tr('Esporta'),heading,resolution?.node,
  original&&p(tr('Anteprima')+' · '+preview+'. '+tr('La scelta vale per i PNG finali e i livelli. Mappe e confronto usano l’anteprima.')),
  dirty&&p(tr('Lo sviluppo verrà completato prima del salvataggio.')),
  p(tr('File aggiuntivi')), ...checks,copy.node,
  hasNative?button(tr('Salva in File'),()=>save('export',{destination:'file'})):
            button(tr('Prepara download'),()=>save('export')),
  hasNative&&button(tr('Salva PNG in Foto'),()=>save('export',{destination:'photo'}),'box'),
  hasNative&&button(tr('Condividi'),()=>save('export',{destination:'share'}),'box'),
  hasNative&&row('file',tr('Scegli singoli file'),tr('Include il rapporto JSON'),()=>save('export')),
  button(tr('Salva in archivio'),()=>save('export',{archive:true}),'box'),
  row('star',tr('Mappa online facoltativa'),tr('Richiede una chiave Astrometry.net'),online));
}
on('save',exportSheet);
function products(saved,done=false){
 const checks=[],items=[];
 for(const f of saved.files){
  const text=f.name+' · '+Math.max(1,Math.round(f.size/1024))+' kB';
  if(hasNative){
   const c=checkbox(text,f.name.endsWith('_finale.png'));items.push(c.node);checks.push([c.box,f]);
  }else items.push(link(f.id,f.name,text));
 }
 function send(destination){
  const files=checks.filter(([b])=>b.checked).map(([,f])=>f);
  if(!files.length)throw Error('Seleziona almeno un file.');
  if(destination==='photo'&&files.some(f=>!f.name.toLowerCase().endsWith('.png')))
   throw Error('Per Foto seleziona solo PNG. Per gli altri prodotti scegli File.');
  if(locked)throw Error('Attendi il completamento.');
  close();return launch('share',{ids:files.map(f=>f.id),destination});
 }
 sheet(saved.temporary?tr('File pronti'):done?tr('Esportazione completata'):tr('File esportati'),
  p(saved.temporary?tr('File temporanei. Salva quelli che vuoi conservare prima di chiudere.'):saved.folder),...items,
  hasNative&&button(tr('Salva in File'),()=>send('file')),hasNative&&button(tr('Salva PNG in Foto'),()=>send('photo'),'box'),
  hasNative&&button(tr('Condividi'),()=>send('share'),'box'),
  saved.temporary?button(tr('Torna alla foto'),close,'box'):button(tr('Torna all’archivio'),archive,'box'));
}
async function archive(){
 const {jobs}=await api('archive');
 sheet(tr('Archivio'),!jobs.length&&p(tr('Qui troverai le copie salvate in archivio.')),
  ...jobs.map(folder=>row('folder',folder,'',async()=>products(await api('products',{folder})))));
}
// Translate the displayed journal only. Preserve the original for support and copies.
function displayLog(log){
 if(i18n.language==='it')return log;
 return log.split('\n').map(line=>{
  const parts=line.split(' | ');
  if(parts.length<4||!/^\d{4}-\d{2}-\d{2} /.test(parts[0]))return line;
  const event=parts[1];
  parts[1]=tr(event);
  if(parts.length===4&&event!=='SALVATA'&&event!=='ELABORAZIONE')parts[2]=tr(parts[2]);
  parts[parts.length-1]=tr(parts[parts.length-1]);
  return parts.join(' | ');
 }).join('\n');
}
async function diagnostics(){
 const s=await api('diagnostics');
 const log=s.log;
 sheet(tr('Diagnostica'),p(tr('Sviluppi completati {completed} · Superati {discarded}',{completed:s.completed,discarded:s.discarded})+' · '+tr(s.memory)),
  p(s.path),el('pre',displayLog(log)),
  dirty&&!locked&&button(tr('Riprova sviluppo'),()=>{close();queueRender()}),
  button(tr('Copia diario'),async()=>{
   if(navigator.clipboard?.writeText)await navigator.clipboard.writeText(log);
   else{
    const t=el('textarea');t.value=log;$('content').append(t);t.select();const ok=document.execCommand('copy');t.remove();
    if(!ok)throw Error('Seleziona e copia il testo del diario.');
   }
   close();notify('Diario copiato');
  },'box'),hasNative?button(tr('Salva diario in File'),()=>{
   if(locked)throw Error('Attendi il completamento.');
   close();return launch('share',{ids:['diagnostica.txt'],destination:'file'});
  }):link('diagnostica.txt','Skycrome_diagnostica.txt',tr('Scarica diario')));
}
on('status',diagnostics);
let engineVersion='';
function more(){
 const language=options(i18n.languages,i18n.language);
 language.id='language';
 for(const option of language.options)option.lang=option.value;
 language.onchange=()=>guard(async()=>{
  language.disabled=true;
  try{
   await i18n.setLanguage(language.value);
   translateShell();
   if(desc){updateLabels();showEditor();updateLayerLabel();if(layer==='map')draw()}
   if(currentStatus){
    status(...currentStatus);
    if(opening)$('loadText').textContent=tr(currentStatus[0]);
   }
   if(!desc&&!opening&&$('controlPane').querySelector('.waiting')){
    $('controlPane').replaceChildren(el('div',tr('Tocca Apri per scegliere una foto o l’esempio.'),'waiting'));
   }
   resize();
   if(language.isConnected){more();$('language').focus()}
  }finally{language.value=i18n.language;language.disabled=false}
 });
 sheet('Skycrome',field(tr('Lingua'),language),
 row('history',tr('Archivio'),tr('Risultati salvati in Skycrome'),archive),
 row('moon',document.documentElement.classList.contains('night')?tr('Disattiva modalità notte'):tr('Modalità notte'),tr('Filtro rosso solo sullo schermo'),()=>{document.documentElement.classList.toggle('night');close()}),
 row('book',tr('Diagnostica'),tr('Stato del motore e diario'),diagnostics),row('info',tr('Guida rapida'),'Skycrome '+$('about').querySelector('span').textContent+(engineVersion?' · '+tr('Motore')+' '+engineVersion:''),help));
}
on('more',more);
async function start(){
 historyButtons();resize();
 try{
  const s=await api('state',{},null,opening?.controller.signal);hasNative=s.native;engineVersion=s.engine;
  if(s.result)await install(s.result,epoch,true,s.demo);
  if(s.busy){
   lock(true);
   if(s.kind==='load')newOpening(s.ticket);
   await watch(s.seq,epoch,s.kind==='load');
  }
  else if(!s.result)await load('demo');
  if(s.notice)sheet(tr('Sessione precedente'),p(tr('L’ultima operazione non ha registrato la conclusione.')),p(displayLog(String(s.notice))),button(tr('Apri diario'),diagnostics),button(tr('Continua'),close,'box'));
 }catch(e){handleError(e,true)}
}
guard(start);
})();
