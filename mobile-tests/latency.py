"""Latenza dell'anteprima durante la regolazione di Gamma sulla demo NGC 2174.

Da radice progetto, con Playwright per Python e Chromium installati:
    python mobile-tests/latency.py --output latenza.json
    python mobile-tests/latency.py --detail --output latenza_dettagli.json
Per selezionare un eseguibile locale impostare CHROME. La finestra mobile emulata
non misura un iPhone. Il tempo input → callback rAF successiva comprende il lavoro
del thread JS prima del callback, non la presentazione fisica sullo schermo.
"""
import argparse
from collections import Counter
from contextlib import contextmanager
import json
from math import ceil
import os
from pathlib import Path
import platform
import signal
from statistics import median
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
GAMMA = '#controlPane input[data-key="finish.gamma"]'
NOISE = '#controlPane input[data-key="noise_amount"]'
VIEW = dict(width=393,height=852)
BACKENDS = {'swiftshader':['--use-angle=swiftshader','--enable-unsafe-swiftshader'],
            'cpu':['--disable-webgl']}
TIMEOUT = 120000


@contextmanager
def local_server(language=None):
    """Una sessione pulita per ogni browser, senza risorse di rete esterne."""
    env = dict(os.environ, OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1')
    if language is not None:
        env['SKYCROME_LANG'] = language
    with tempfile.TemporaryDirectory() as work:
        args = [sys.executable,'-B','mobile-app/main.py','--no-browser','--root',work]
        with subprocess.Popen(args,cwd=ROOT,env=env,stdout=subprocess.PIPE,text=True) as proc:
            try:
                url = proc.stdout.readline().strip()
                if urlsplit(url).hostname != '127.0.0.1':
                    raise RuntimeError('Avvio locale non riuscito.')
                yield url
            finally:
                if proc.poll() is None:
                    if os.name == 'nt':
                        proc.terminate()
                    else:
                        proc.send_signal(signal.SIGINT)
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()


def metrics(values):
    seq = sorted(values)
    assert seq and seq[0] >= 0
    return dict(n=len(seq),p50_ms=round(median(seq),2),
                p95_ms=round(seq[ceil(.95*len(seq))-1],2),max_ms=round(seq[-1],2),
                over_100_ms=sum(x>100 for x in seq))


def state(page):
    response = page.request.get(page.url+'api/state')
    try:
        assert response.ok, response.status
        data = response.json()
        assert not data['error'],data['error']
        return data
    finally:
        response.dispose()


def until(page, condition):
    limit = time.monotonic()+TIMEOUT/1000
    while time.monotonic()<limit:
        data = state(page)
        if condition(data):
            return data
        page.wait_for_timeout(85)
    raise RuntimeError('Revisione non arrivata: '+data['message'])


# Warm up GL / JS and read pixels BETWEEN, never inside, timing windows.
PROBE = """async selector => {
  const inp=document.querySelector(selector), canvas=document.querySelector('#photo');
  const copy=document.createElement('canvas');
  copy.width=80; copy.height=45;
  const ctx=copy.getContext('2d',{willReadFrequently:true});
  async function sample(v) {
    inp.value=v; inp.dispatchEvent(new Event('input',{bubbles:true}));
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    if (+inp.value!==v || !canvas.getClientRects().length) throw Error('Anteprima non attiva');
    ctx.drawImage(canvas,0,0,80,45);
    const data=ctx.getImageData(0,0,80,45).data;
    let sum=0;
    for(let i=0;i<data.length;i+=4) sum+=data[i]+data[i+1]+data[i+2];
    return +(sum/(80*45*3)).toFixed(3);
  }
  return {gamma110:await sample(1.1), gamma150:await sample(1.5)};
}"""


# Noise control can leave mean brightness unchanged. Compare corresponding
# RGB samples at native canvas scale instead of the average of a thumbnail.
DETAIL_PROBE = """async selector => {
  const inp=document.querySelector(selector), canvas=document.querySelector('#photo');
  const copy=document.createElement('canvas');
  copy.width=320; copy.height=180;
  const ctx=copy.getContext('2d',{willReadFrequently:true});
  async function sample(v) {
    inp.value=v; inp.dispatchEvent(new Event('input',{bubbles:true}));
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    if (+inp.value!==v || !canvas.getClientRects().length) throw Error('Anteprima non attiva');
    ctx.drawImage(canvas,Math.floor(canvas.width/2)-160,Math.floor(canvas.height/2)-90,
                  320,180,0,0,320,180);
    return ctx.getImageData(0,0,320,180).data;
  }
  const a=await sample(15), b=await sample(85);
  let changed=0, abs=0;
  for(let i=0;i<a.length;i+=4) {
    const diff=Math.abs(a[i]-b[i])+Math.abs(a[i+1]-b[i+1])+Math.abs(a[i+2]-b[i+2]);
    if(diff) changed++;
    abs+=diff;
  }
  return {changed,total:320*180,meanAbsRGB:+(abs/(320*180*3)).toFixed(4)};
}"""


# Events alternate without change, just as a finger remains down. The callback
# registered by the app's input handler runs before our next rAF observation.
SAMPLE = """async ([selector,n,lo,hi]) => {
  const inp=document.querySelector(selector), status=document.querySelector('#status');
  const frame=()=>new Promise(resolve=>requestAnimationFrame(()=>resolve(performance.now())));
  const times=[], handlers=[], stages=[];
  await frame();
  for(let i=0;i<n;i++) {
    const next=i%2 ? hi : lo;
    const t=performance.now();
    inp.value=next;
    inp.dispatchEvent(new Event('input',{bubbles:true}));
    handlers.push(performance.now()-t);
    const end=await frame();
    if (!inp.isConnected || inp.disabled || +inp.value!==next)
      throw Error('Il cursore non ha seguito lo spostamento');
    if (status.dataset.stage==='error') throw Error(status.innerText);
    times.push(end-t); stages.push(status.dataset.stage);
  }
  return {times,handlers,stages};
}"""


def measure(page, frames, active, slider):
    if slider==NOISE:
        lo,hi = 15,85
        pixels = page.evaluate(DETAIL_PROBE,slider)
        assert pixels['changed']>0,pixels
    else:
        lo,hi = 1.10,1.50
        pixels = page.evaluate(PROBE,GAMMA)
        assert pixels['gamma150']>pixels['gamma110']+1,pixels
    before = state(page)
    sample = page.evaluate(SAMPLE,[slider,frames,lo,hi])
    after = state(page)
    assert before['seq']==after['seq'], 'Nuova revisione durante il trascinamento'
    for s in (before,after):
        assert s['busy']==active and (not active or s['kind']=='render'), (s['kind'],s['busy'])
    return dict(seq=before['seq'],pixels=pixels,stages=dict(Counter(sample['stages'])),
                input_to_raf=metrics(sample['times']),handler=metrics(sample['handlers']),
                samples_ms=[round(t,3) for t in sample['times']])


def drag(page,selector):
    """Use a browser-generated change to launch the first exact render."""
    slider = page.locator(selector)
    slider.scroll_into_view_if_needed()
    box = slider.bounding_box()
    start,stop = slider.evaluate("""input => {
      const percent=v=>(v-(+input.min))/(+input.max-input.min);
      window.dragInfo={start:+input.value,inputs:0,changes:0,ms:[]};
      input.addEventListener('input',e=>{
        if(!e.isTrusted)return;
        const t=performance.now(); dragInfo.inputs++;
        requestAnimationFrame(()=>dragInfo.ms.push(performance.now()-t));
      });
      input.addEventListener('change',e=>{ if(e.isTrusted)dragInfo.changes++; });
      const target=input.dataset.key==='noise_amount' ? (+input.value>50 ? 35 : 65)
                                                   : (+input.value>1.3 ? 1.13 : 1.48);
      return [percent(+input.value),percent(target)];
    }""")
    # Account for the 19 CSS px thumb when targeting the range track.
    x = lambda ratio: box['x']+9.5+ratio*(box['width']-19)
    y = box['y']+box['height']/2
    page.mouse.move(x(start),y)
    page.mouse.down()
    page.mouse.move(x(stop),y,steps=18)
    page.mouse.up()
    info = page.evaluate('() => new Promise(resolve=>requestAnimationFrame(()=>resolve(window.dragInfo)))')
    info['end'] = float(slider.input_value())
    assert info['inputs']>=3 and info['changes']==1 and abs(info['start']-info['end'])>.2, info
    info['input_to_raf'] = metrics(info.pop('ms'))
    return info


def run(browser, url, backend, frames, detail=False):
    page = browser.new_page(viewport=VIEW,is_mobile=True,has_touch=True,device_scale_factor=1,locale='it-IT')
    errors = []
    page.on('pageerror',lambda error: errors.append(str(error)))
    page.goto(url)
    page.wait_for_selector('body[data-ready="true"] '+GAMMA,timeout=TIMEOUT)
    page.wait_for_selector('#status[data-stage="ready"]',timeout=TIMEOUT)
    page.wait_for_selector('#exact:visible',timeout=TIMEOUT)
    page.wait_for_function("""()=>{const im=document.querySelector('#exact');
                          return im.complete && im.naturalWidth>0}""",timeout=TIMEOUT)
    initial = page.evaluate("""() => {
      const exact=document.querySelector('#exact'), c=document.querySelector('#photo');
      const gl=c.getContext('webgl2'), ext=gl?.getExtension('WEBGL_debug_renderer_info');
      return {revision:document.body.dataset.revision,size:[exact.naturalWidth,exact.naturalHeight],
              preview:[c.width,c.height],webgl2:!!gl,
              renderer:gl ? gl.getParameter(ext?.UNMASKED_RENDERER_WEBGL || gl.RENDERER) : 'Canvas 2D'};
    }""")
    assert initial['size']==[1536,864] and state(page)['demo'], initial
    assert initial['webgl2']==(backend=='swiftshader'),initial
    result = dict(backend=backend,chrome=browser.version,initial=initial)
    selector = NOISE if detail else GAMMA
    if detail:
        page.locator('#tabs [data-tab="detail"]').click()
        page.wait_for_selector(NOISE)
        result['control'] = 'noise_amount'
        result['percent'] = [15,85]
    result['idle'] = measure(page,frames,False,selector)
    result['drag'] = drag(page,selector)
    work = until(page,lambda s:s['busy'] and s['kind']=='render')
    assert work['seq']>result['idle']['seq']
    page.wait_for_selector('#status[data-stage="work"]', timeout=5000)
    result['busy'] = measure(page,frames,True,selector)
    assert work['seq']==result['busy']['seq']
    # Commit the visible value. Confirm that the last exact revision wins.
    page.locator(selector).dispatch_event('change')
    last = until(page,lambda s:not s['busy'] and s['seq']>work['seq'])
    page.wait_for_function("""seq=>{
      const im=document.querySelector('#exact');
      return document.body.dataset.revision===seq && im.complete && im.naturalWidth===1536 &&
        document.querySelector('#status').dataset.stage==='ready' && im.getClientRects().length>0;
    }""",arg=str(last['seq']),timeout=TIMEOUT)
    opts = last['result']['recipe']['options']
    if detail:
        final = opts['noise_amount']
        assert final==(.15 if frames%2 else .85) and final==float(page.locator(NOISE).input_value())/100
    else:
        final = opts['finish']['gamma']
        assert final==(1.1 if frames%2 else 1.5) and final==float(page.locator(GAMMA).input_value())
    assert not last['result']['cached']
    assert not errors,errors
    result['exact'] = dict(revision=page.locator('body').get_attribute('data-revision'),
                           seq=last['seq'],seconds=last['result']['seconds'])
    result['exact']['noise_amount' if detail else 'gamma'] = final
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend',choices=['both',*BACKENDS],default='both')
    parser.add_argument('--frames',type=int,choices=range(40,61),default=48)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--detail', action='store_true',help='Dosaggio rumore fra 15 e 85 per cento')
    args = parser.parse_args()
    report = dict(view=VIEW,python=platform.python_version(),platform=platform.system(),
                  arch=platform.machine(),runs=[])
    with sync_playwright() as pw:
        for name,flags in BACKENDS.items():
            if args.backend not in ('both',name):
                continue
            with local_server() as url:
                browser = pw.chromium.launch(executable_path=os.environ.get('CHROME'),args=flags)
                try:
                    record = run(browser,url,name,args.frames,args.detail)
                finally:
                    browser.close()
            report['runs'].append(record)
            print(json.dumps(record,ensure_ascii=False),flush=True)
            if args.output:
                args.output.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')


if __name__ == '__main__':
    main()
