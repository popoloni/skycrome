"""Verifica sul programma reale con Playwright e Chromium, senza servizi esterni.

python mobile-tests/browser.py [--image IMG_6083.TIF] [--output browser.json]
L'eventuale variabile CHROME individua un eseguibile locale.
"""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import time

from PIL import Image
from playwright.sync_api import sync_playwright
from latency import local_server, state, GAMMA

def pixels(data):
    with Image.open(BytesIO(data)) as im:
        return sha256(im.convert('RGB').tobytes()).hexdigest()

def run(page, url, source):
    checks = []
    def ok(title):
        checks.append(title)
        print('OK', title, flush=True)
    records = {'checks': checks}
    errors, external = [], []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('request',lambda r: external.append(r.url) if not r.url.startswith(url) else None)
    page.set_default_timeout(10000)
    page.goto(url)
    loc = page.locator
    hit = page.click
    def choose(text):
        loc('#content').get_by_text(text,exact=True).first.click()
    def ready(previous=-1):
        page.wait_for_function("""n=> document.querySelector('#status').dataset.stage==='error' ||
          (document.body.dataset.ready==='true' && Number(document.body.dataset.revision)>n &&
           document.querySelector('#status').dataset.stage==='ready' &&
           document.querySelector('#exact').complete && document.querySelector('#exact').naturalWidth>0)""",
           arg=previous, timeout=150000)
        assert loc('#status').get_attribute('data-stage')=='ready',loc('#message').inner_text()
        return int(loc('body').get_attribute('data-revision'))
    def check_export():
        page.wait_for_function("""()=>document.querySelector('#sheetTitle').textContent==='Esportazione completata'
             ||document.querySelector('#status').dataset.stage==='error'""",timeout=150000)
        assert loc('#sheetTitle').inner_text()=='Esportazione completata',loc('#message').inner_text()
        job = state(page)['saved']
        return [f['name'] for f in job['files']]
    first=ready()
    assert state(page)['result']['cached'] and loc('#object').inner_text()=='NGC 2174'
    ok('Esempio NGC 2174, profilo e mappa locale')
    for w,h in [(320,568),(375,667),(390,844),(844,390),(768,1024),(1440,900),(393,852)]:
        page.set_viewport_size(dict(width=w,height=h))
        page.wait_for_timeout(70)
        for selector in ('#open','#save','#more','#viewport','#tabs','#status','#controlPane'):
            r=loc(selector).bounding_box()
            assert r and r['x']>=-1 and r['y']>=-1 and r['x']+r['width']<=w+1 and r['y']+r['height']<=h+1, (selector,r,w,h)
    ok('Sette dimensioni da 320 × 568 a 1440 × 900')
    hit('#expand')
    assert not loc('aside').is_visible()
    hit('#expand')
    hit('#zoom')
    assert '100%' == loc('#zoom').inner_text()
    hit('#zoom')
    for k in ('diffuse','stars','map','final'):
        hit('[data-layer="'+k+'"]')
        page.wait_for_function("() => document.querySelector('#exact').naturalWidth>0")
        assert loc('#exact').get_attribute('src').endswith(state(page)['result']['media'][k])
    hit('#split')
    r=loc('#picture').bounding_box()
    page.mouse.click(r['x']+r['width']*.31, r['y']+r['height']*.5)
    page.wait_for_timeout(90)
    assert abs(float(loc('#divider').evaluate('e=>parseFloat(e.style.left)'))-31)<1
    assert loc('#before').evaluate('e=>e.naturalWidth===1536') and loc('#exact').is_visible()
    hit('#split')
    ok('Zoom 1 a 1, schermo intero, quattro livelli, confronto scorrevole')
    hit('#more'); choose('Modalità notte')
    assert loc('html.night').count()==1
    hit('#more'); choose('Disattiva modalità notte')
    hit('#status'); assert 'INIZIO' in loc('#content pre').inner_text();hit('#close')
    ok('Modalità notte e accesso al diario')
    hit('#profile'); loc('#content select').first.select_option(label='Delicato')
    loc('#content select').last.select_option(label='Deconvoluzione')
    choose('Applica profilo')
    assert loc('#profName').inner_text()=='Deconvoluzione'
    hit('#undo'); assert loc('#profName').inner_text()=='Nebulosa intensa'
    hit('#redo'); assert loc('#profName').inner_text()=='Deconvoluzione'
    hit('#undo')
    hit('#inspect')
    loc('#content select').last.select_option('yes')
    choose('Ricalcola in automatico')
    page.wait_for_function("()=>document.querySelector('#mediaInfo').textContent.includes('Mosaico')")
    hit('#undo')
    page.wait_for_function("()=>!document.querySelector('#mediaInfo').textContent.includes('Mosaico')")
    ok('Modulo, tipo immagine, annulla e ripeti')
    hit('[data-tab=color]');loc('#controlPane').get_by_text('Profilo',exact=True).click()
    hit('[data-key=stellar_balance]')
    hit('[data-tab=light]')
    loc(GAMMA).fill('1.14')
    page.wait_for_selector('#photo:visible')
    page.wait_for_selector('#status[data-stage=work]')
    assert state(page)['busy']
    loc(GAMMA).fill('1.12')
    loc(GAMMA).fill('1.18')
    hit('#undo')
    assert loc(GAMMA).input_value()=='1.12'
    hit('#redo')
    assert loc(GAMMA).input_value()=='1.18'
    rev=ready(first)
    data=state(page)
    assert data['result']['recipe']['options']['finish']['gamma']==1.18 and data['result']['recipe']['options']['stellar_balance']
    assert data['discarded']>=1
    records['discarded']=data['discarded']
    ok('Bilanciamento stellare e ultima modifica durante un calcolo')
    hit('#presets');choose('Salva regolazioni attuali')
    loc('#content input').first.fill('Prova 3')
    choose('Salva');page.wait_for_selector('#sheet',state='hidden')
    hit('#reset')
    # Finish the reset before reapplying the preset. Within the debounce
    # window the editor correctly coalesces both edits into a no-op.
    rev=ready(rev)
    assert float(loc(GAMMA).input_value())==1
    hit('#presets');choose('Prova 3');choose('Applica preset')
    page.wait_for_function("s=>document.querySelector(s).value==='1.18'",arg=GAMMA)
    rev=ready(rev)
    hit('#presets');choose('Prova 3');choose('Elimina preset');choose('Conferma eliminazione')
    page.wait_for_selector('#content input',state='detached')
    page.wait_for_function("()=>document.querySelector('#sheetTitle').innerText==='Preset'")
    assert 'Prova 3' not in loc('#content').inner_text()
    hit('#close')
    ok('Salvataggio, ripristino, applicazione ed eliminazione preset')
    hit('#save')
    for name in ['layers','compare','solve']:
        loc('#content input[name='+name+']').check()
    choose('Salva in archivio')
    names=check_export()
    assert len(names)>=6,names
    data=state(page)
    for layer,suffix in [('final','_finale.png'),('diffuse','_senza_stelle.png'),('stars','_stelle_ridotte.png')]:
        saved,=[s for s in data['saved']['files'] if s['name'].endswith(suffix)]
        exact=page.request.get(url+'media/'+data['result']['media'][layer]).body()
        with page.expect_download() as download:
            loc('#content a[download="'+saved['name']+'"]').click()
        digest=pixels(exact)
        assert digest==pixels(Path(download.value.path()).read_bytes())
        records[layer]=digest
    choose('Torna all’archivio')
    choose(data['saved']['folder'])
    page.wait_for_selector('#content a')
    assert len(names)==loc('#content a').count()
    hit('#close')
    ok('Tre PNG scaricati identici pixel per pixel alla vista esatta, archivio e mappa')
    page.reload()
    assert ready()==rev and loc(GAMMA).input_value()=='1.18'
    ok('Riapertura della sessione')
    loc('#files').set_input_files({'name':'invalida.png','buffer':b'bad','mimeType':'image/png'})
    page.wait_for_selector('#status[data-stage=error]')
    assert not loc('#open').is_disabled() and loc('#exact').is_visible()
    ok('Recupero da input illeggibile')
    hit('#open')
    loc('#content select').select_option('1280')
    with page.expect_file_chooser() as picker:
        choose('File')
    picker.value.set_files(str(source))
    page.wait_for_selector('#loading:visible')
    rev=ready(rev)
    assert not state(page)['demo']
    records['upload']=loc('#mediaInfo').text_content()
    assert loc('#exact').evaluate('e=>Math.max(e.naturalWidth,e.naturalHeight)')<=1280
    ok('Caricamento da File a 1280 px e suggerimento automatico')
    if source.suffix.lower() in ('.tif','.tiff'):
        hit('#save')
        assert loc('input[name=png16]').is_checked()
        choose('Salva in archivio');names=check_export()
        assert any('16' in n and n.endswith('.png') for n in names)
        hit('#close');ok('TIFF, esportazione supplementare a 16 bit')
    hit('#open')
    with page.expect_file_chooser() as picker:
        choose('Foto')
    picker.value.set_files(str(source))
    page.wait_for_selector('#cancel:enabled')
    hit('#cancel')
    page.wait_for_selector('#loading',state='hidden')
    assert ready()==rev and not loc('#save').is_disabled()
    ok('Annullamento del secondo caricamento e conservazione della prima vista')
    # Simula la finestra tra conferma lato motore e ultimo poll del browser.
    # Annulla non deve mai lasciare la ricetta TIFF sopra i livelli della demo.
    held=[]
    def pause(route):
        # Emula una risposta in ritardo, senza alterare lo stato del motore.
        response=route.fetch()
        current=response.json()
        current['busy']=True
        current['message']='Attesa ultimo aggiornamento'
        held.append(current['seq'])
        route.fulfill(json=current)
    page.route('**/api/state',pause)
    hit('#open'); choose('Esempio incluso')
    page.wait_for_selector('#cancel:enabled')
    deadline=time.monotonic()+120
    while time.monotonic()<deadline:
        page.wait_for_timeout(60)
        live=state(page)
        if held and live['demo'] and not live['busy']:
            break
    assert held and live['demo'] and live['frame']!=data['frame']
    with page.expect_response('**/api/cancel'):
        hit('#cancel')
    page.unroute('**/api/state',pause)
    ready(rev)
    assert loc('#object').inner_text()=='NGC 2174' and loc('#profName').inner_text()=='Nebulosa intensa'
    assert loc('#exact').evaluate('e=>e.naturalWidth')==1536
    ok('Annullamento simultaneo alla conferma di un nuovo fotogramma')
    assert not errors,errors
    assert not external,external
    ok('Nessuna eccezione JavaScript o richiesta esterna')
    return records

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image',type=Path,default=Path(__file__).resolve().parents[1]/'mobile-app/demo/NGC2174.png')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    with local_server(language='it') as url, sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROME'),args=['--disable-webgl','--disable-gpu'])
        try:
            page=browser.new_page(viewport=dict(width=393,height=852),is_mobile=True,has_touch=True,locale='it-IT')
            page.on('pageerror',lambda e: print('Errore nella pagina',e,flush=True))
            try:
                result=run(page,url,args.image.resolve())
            except Exception:
                print(page.locator('body').inner_text()[-900:],flush=True)
                raise
            if args.output:
                args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        finally:
            browser.close()

if __name__=='__main__':
    main()
