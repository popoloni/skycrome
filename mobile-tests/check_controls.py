"""Collaudo locale dei controlli, senza ponte o foto.

Richiede Playwright per Python e Chromium sul computer di sviluppo.
Impostare CHROME sul percorso dell'eseguibile se non si usa il Chromium
di Playwright. Avviare con python3 mobile-tests/check_controls.py.
"""

import os
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'mobile-app'))

from cielo.profiles import _profiles_for
from cielo.controls import control_fields
from cielo.algorithms.advanced import ADVANCED_RANGES
from cielo.locales.controls import CONTROLS_EN
from cielo.locales.engine import ENGINE_EN
from skymobile.host import locale_script


def check(browser,width,language):
    # Union of profile-specific controls. The synthetic form is never rendered
    # as a photograph; it exercises all editor keys without a server or bridge.
    fields, options = {}, {}
    for linear in (True,False):
        info = dict(format='TIFF' if linear else 'PNG',linear=linear,bits=16 if linear else 8)
        for profile in _profiles_for(info).values():
            options.update(profile)
            for field in control_fields(profile,linear):
                fields[field['key']] = field
    p=browser.new_page(viewport={'width':width+20,'height':520},has_touch=True,is_mobile=True)
    errors=[]
    p.on('pageerror',lambda e: errors.append(str(e)))
    p.set_content('''<meta name="viewport" content="width=device-width, initial-scale=1"><style>:root {color-scheme:dark;--bg:#081322; --panel:#101f33; --field:#172b44; --edge:#2b405b;--text:#edf5ff; --dim:#a2b8d0; --cyan:#65e4dc; --amber:#ffca76; --lilac:#bcabff;}
    body{padding:10px;margin:0;background:var(--panel)}main{height:490px;overflow:auto;}</style><main></main>''')
    p.add_style_tag(path=ROOT/'mobile-app/web/controls.css')
    p.add_script_tag(content=locale_script(language).decode('utf-8'))
    p.add_script_tag(path=ROOT/'mobile-app/web/controls.js')
    p.evaluate('''([fields,options,ranges,translations])=>{
    window.fields=fields;window.opts=options;window.ranges=ranges;window.events=[];window.recipe={options:structuredClone(opts)};
    window.translations=translations;
    window.editor=new SkyControls(document.querySelector('main'),{input(){events.push('i')},commit(){events.push('c')}});
    window.start=t=>editor.show(t,recipe,fields,opts,true);
    start('light');
    }''',[list(fields.values()),options,ADVANCED_RANGES,{**ENGINE_EN,**CONTROLS_EN}])
    assert p.evaluate('SkyI18n.language')==language
    english=language=='en'
    assert p.locator('.sc-choice').first.inner_text()==('Tones' if english else 'Toni')
    sample = p.evaluate(r'''() => {
     const required = new Set([...Object.keys(ranges).map(k=>'advanced.'+k),...fields.map(f=>f.key),'noise_amount','advanced.blend']);
     for(const section of ['finish','diffuse_finish','stars_finish']){
       for(const name of ['black','white','gamma','contrast']) required.add(section+'.'+name);
       for(const ch of ['rgb','red','green','blue']) for(let i=0;i<4;i++) required.add(section+'.'+ch+'.'+i);
     }
     const total=required.size;
     const main=document.querySelector('main');
     const issues=[];
     const snapshot=JSON.stringify(opts);
     const en=SkyI18n.language==='en';
     const reset=en?'Reset to':'Ripristina';
     const fieldNames=new Map(fields.map(f=>[f.key,en ? translations[f.title] : f.title]));
     for(const tab of ['light','detail','stars','color','curves']){
       start(tab);
       for(const btn of document.querySelectorAll('.sc-groups button')){
         btn.click();
         for(const channel of tab==='curves'?document.querySelectorAll('.sc-channels button'):[null]){
           if(channel) channel.click();
           if(main.scrollWidth>main.clientWidth) issues.push('Overflow '+btn.innerText);
           for(const label of main.querySelectorAll('.sc-choice,.sc-note,.sc-name,.sc-sub,option,.sc-reset')){
             const shown=label.textContent;
             if(en && translations[shown] && translations[shown]!==shown) issues.push('untranslated '+shown);
             if(/[{}]/.test(shown)) issues.push('unfilled template '+shown);
           }
           for(const entry of document.querySelectorAll('main [data-key]')){
             const key=entry.dataset.key;
             if(!required.has(key) && !/^(?:stars|diffuse)_finish\.(?:black|white|gamma|contrast)$/.test(key)) issues.push('extra '+key);
             required.delete(key);
             const val=()=>key.split('.').reduce((acc,k)=>acc?.[k],recipe.options);
             if(entry.getBoundingClientRect().height<44) issues.push('touch '+key);
             if(!entry.getAttribute('aria-label')) issues.push('missing label '+key);
             if(fieldNames.has(key) && entry.getAttribute('aria-label')!==fieldNames.get(key)) issues.push('field label '+key);
             events.length=0;
             if(entry.type==='range'){
               const init=+entry.value;
               const next=init===+entry.max ? +entry.min : +entry.max;
               if(key.startsWith('advanced.')){
                 const ref=ranges[key.split('.')[1]];
                 if(+entry.min!==ref[0]||+entry.max!==ref[1]||init!==ref[2]) issues.push('range '+key);
               }
               entry.value=next;
               entry.dispatchEvent(new Event('input'));
               entry.dispatchEvent(new Event('change'));
               const scaled=key==='noise_amount'||fields.some(f=>f.key===key);
               if(val()!==next/(scaled?100:1)) issues.push('value '+key+' '+val()+' '+next);
               if(events.join('')!=='ic') issues.push('events '+key+' '+events);
               entry.nextElementSibling.click();
               if(main.scrollWidth>main.clientWidth) issues.push('Overflow '+key);
               document.querySelector('.sc-exact [aria-label^="'+reset+'"]').click();
               if(+entry.value!==init) issues.push('reset '+key);
             }else if(entry.type==='checkbox'){
               const before=entry.checked;
               entry.click();
               if(before===val()||events.join('')!=='ic') issues.push('switch '+key+' '+events);
             }else{
               entry.value='screen';
               entry.dispatchEvent(new Event('change'));
               if(val()!=='screen'||events.join('')!=='ic') issues.push('blend');
             }
           }
         }
       }
     }
     if(snapshot!==JSON.stringify(opts)) issues.push('modified defaults');
     return [total,[...required],issues];
    }''')
    print('coverage',language,width,sample)
    assert sample[1:]==[[],[]], sample
    p.evaluate("start('light');events.length=0")
    p.locator('[data-key="finish.gamma"]').press("ArrowRight")
    assert p.evaluate("[recipe.options.finish.gamma,events]")==[1.01,['i','c']]
    assert p.locator('.sc-value').nth(2).inner_text()==('1.01' if english else '1,01')
    p.locator('.sc-value').nth(2).tap()
    assert p.locator('.sc-number').input_value()==('1.01' if english else '1,01')
    p.locator('.sc-number').fill('2.01')
    p.locator('.sc-number').press('Enter')
    assert p.locator('.sc-interval').inner_text()==('From 0.5 to 2 · step 0.01' if english else 'Da 0,5 a 2 · passo 0,01')
    assert p.evaluate("[recipe.options.finish.gamma,events]")==[1.01,['i','c']]
    # Keyboards may use the other language's decimal separator.
    p.locator('.sc-number').fill('1,37')
    p.locator('.sc-number').press('Enter')
    assert p.evaluate("recipe.options.finish.gamma")==1.37
    p.locator('.sc-value').nth(2).tap()
    p.locator('.sc-number').fill('1.39')
    p.locator('.sc-number').press('Enter')
    assert p.evaluate("recipe.options.finish.gamma")==1.39
    p.evaluate("start('curves');events.length=0")
    assert p.locator('.sc-name').first.inner_text()==('Input 32' if english else 'Ingresso 32')
    assert p.locator('.sc-reset').inner_text()==('Reset RGB curve' if english else 'Ripristina curva RGB')
    pos=p.locator('.sc-plot').bounding_box()
    p.mouse.move(pos['x']+.5*pos['width'],pos['y']+.55*pos['height'])
    p.mouse.down()
    p.mouse.move(pos['x']+.5*pos['width'],pos['y']+.4*pos['height'],steps=5)
    p.mouse.up()
    assert p.evaluate('recipe.options.finish.rgb[2] > 128 && recipe.options.finish.rgb[2] < 192')
    assert p.evaluate("events.join('').endsWith('ic') && events.join('').indexOf('c')===events.length-1")
    p.evaluate("start('stars');events.length=0")
    box=p.locator('[data-key="advanced.star_size"]').bounding_box()
    p.mouse.move(box['x']+.5*box['width'],box['y']+12)
    p.mouse.down()
    p.mouse.move(box['x']+.75*box['width'],box['y']+12,steps=6)
    p.mouse.up()
    assert p.evaluate('recipe.options.advanced.star_size > 100')
    assert p.evaluate("events.join('').endsWith('ic') && events.join('').indexOf('c')===events.length-1")
    assert not errors, errors
    p.close()


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get('CHROME'))
        try:
            for language in ('it','en'):
                for width in (295,375,460):
                    check(browser,width,language)
        finally:
            browser.close()

