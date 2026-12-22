/* Skycrome · Editor dei parametri del motore. Nessun accesso al ponte iOS. */
(() => {
  'use strict';
  // Keep the editor usable on its own in the offline control tests.
  const t = (message, values) => window.SkyI18n
    ? window.SkyI18n.t(message, values)
    : message.replace(/\{(\w+)\}/g, (_, key) => values[key]);
  const knots = [32, 64, 128, 192];
  const channels = ['rgb', 'red', 'green', 'blue'];
  const names = ['RGB', 'Rosso', 'Verde', 'Blu'];
  const colors = ['var(--cyan)', '#ff929b', '#92e8ae', '#8ebfff'];
  const constant = (key, label, min, max, initial, unit = '%') =>
    ({key, label, min, max, initial, unit, step: 1, factor: 1});
  const knob = (id, label, min = 0, max = 100, initial = 0, unit) =>
    constant('advanced.' + id, label, min, max, initial, unit);
  const bipolar = (id, label) => knob(id, label, -100);
  const scale = (id, label) => knob(id, label, 0, 200, 100);
  const tint = id => knob(id + '_hue', id === 'red' ? 'Tono rossi' : 'Tono ciano', -30, 30, 0, '°');
  const percent = (key, label, initial = 0) =>
    ({...constant(key, label, 0, 100, initial), factor: 100, step: .001});
  const levels = prefix => [
    constant(prefix + '.black', 'Nero', 0, 254, 0, ''),
    constant(prefix + '.white', 'Bianco', 1, 255, 255, ''),
    {...constant(prefix + '.gamma', 'Gamma', .5, 2, 1, ''), step: .01},
    constant(prefix + '.contrast', 'Contrasto', -100, 100, 0, '')
  ];
  // String entries are conditional controls from control_fields. Every other
  // entry has the same domain and neutral value as the standalone engine.
  const groups = {
    light: [
      ['Toni', [...levels('finish'), 'stretch', 'contrast', 'boost_signal']],
      ['Cielo', [knob('sky_target', 'Fondo cielo', 0, 70, 0, ''),
        knob('sky_softness', 'Morbidezza'), knob('faint_lift', 'Veli deboli'),
        knob('highlights', 'Alte luci'), 'sky_transition', 'neutralize'],
        'Fondo cielo da 1 a 70 su 255. Auto mantiene il valore del profilo. Alte luci comprime le zone brillanti.'],
      ['Gradiente', ['gradient', 'mosaic_strength',
        knob('grid_scale', 'Campioni', 50, 200, 100), knob('gradient_protect', 'Proteggi nubi')],
        'I campioni grandi seguono le variazioni più ampie del fondo.', 'gradient'],
      ['Fusione', [{key: 'advanced.blend', type: 'blend', label: 'Metodo', initial: 'add'},
        knob('diffuse_opacity', 'Diffuso', 0, 100, 100), knob('protect_lights', 'Proteggi luci')],
        'Regola il contributo stellare in Stelle. Le immagini esportate restano sommabili con entrambi i metodi.']
    ],
    detail: [
      ['Rumore', [percent('noise_amount', 'Dosaggio', 100), 'denoise_luma', 'denoise_chroma',
        'sky_cleanup', knob('sky_denoise', 'Solo cielo'), knob('preserve_faint', 'Veli deboli'),
        knob('preserve_texture', 'Trama'), knob('noise_scale', 'Scala rumore', 50, 200, 100)],
        'Il dosaggio moltiplica la riduzione del rumore del profilo. Aumenta Veli deboli e Trama per conservare più segnale.'],
      ['Deconvoluzione', ['deconvolution', 'deconv_detail', 'deconv_stars',
        knob('psf_scale', 'Scala PSF', 60, 160, 100), knob('ring_guard', 'Anti anelli'),
        knob('deconv_threshold', 'Soglia rumore'), knob('regularization', 'Regolarità', 40, 200, 100)],
        'La deconvoluzione richiede una misura attendibile delle stelle nel campo.', 'deconvolution'],
      ['Scale', [bipolar('fine_detail', 'Fine'), bipolar('medium_detail', 'Media'), bipolar('large_detail', 'Ampia')],
        'Modifica il recupero dei dettagli nella deconvoluzione.', 'deconvolution'],
      ['Nitidezza', ['sharpen', bipolar('local_small', 'Dettagli fini'),
        bipolar('local_medium', 'Strutture medie'), bipolar('local_large', 'Strutture ampie')],
        'Le tre scale regolano il contrasto locale del diffuso.']
    ],
    stars: [
      ['Profilo', [knob('stars_opacity', 'Opacità', 0, 100, 100), knob('star_size', 'Diametro', 50, 150, 100),
        scale('star_light', 'Luminosità'), knob('halo_reduction', 'Riduci aloni'), knob('protect_stars', 'Stelle deboli')],
        'Opacità controlla il contributo in fusione. Stelle deboli protegge i picchi più tenui.'],
      ['Separa', ['star_reduction', 'shape_correction', 'dense_stars', knob('star_threshold', 'Soglia', 60, 150, 100)],
        'Abbassa la soglia per includere sorgenti più deboli. Una soglia molto bassa può includere anche rumore.'],
      ['Colore', [scale('star_color', 'Saturazione'), bipolar('star_temperature', 'Temperatura'), bipolar('star_tint', 'Tinta')]],
      ['Spike', [knob('spike_strength', 'Intensità'), knob('spike_length', 'Lunghezza', 20, 200, 100),
        knob('spike_angle', 'Angolo', 0, 89, 0, '°'), knob('spike_threshold', 'Soglia', 20, 100, 80), 'artificial_spikes'],
        'Gli spike sono artificiali. Un’intensità sopra zero sostituisce gli eventuali spike del profilo.']
    ],
    color: [
      ['Diffuso', [scale('color_gain', 'Saturazione'), bipolar('vibrance', 'Vividezza'),
        bipolar('temperature', 'Temperatura'), bipolar('tint', 'Tinta'), knob('suppress_green', 'Riduci verde')]],
      ['Caldi', [bipolar('sat_red', 'Rossi'), bipolar('sat_yellow', 'Gialli'), bipolar('sat_magenta', 'Magenta'), tint('red')]],
      ['Freddi', [bipolar('sat_green', 'Verdi'), bipolar('sat_cyan', 'Ciano'), bipolar('sat_blue', 'Blu'), tint('cyan')]],
      ['Profilo', ['saturation', 'galaxy_tint', 'halpha_color', 'sky_warmth', 'stellar_balance']]
    ],
    curves: [['Finale', 'finish'], ['Diffuso', 'diffuse_finish'], ['Stelle', 'stars_finish']]
  };
  const labels = {
    star_reduction: 'Riduzione', shape_correction: 'Arrotonda', artificial_spikes: 'Dal profilo',
    saturation: 'Saturazione', galaxy_tint: 'Tinta malva', halpha_color: 'Rosso Hα',
    sky_warmth: 'Calore cielo', sky_transition: 'Transizione', mosaic_strength: 'Mosaico',
    sky_cleanup: 'Pulizia fondo', denoise_luma: 'Luminanza', denoise_chroma: 'Crominanza',
    deconv_detail: 'Diffuso', deconv_stars: 'Stelle', sharpen: 'Nitidezza',
    contrast: 'Contrasto locale', boost_signal: 'Segnale', stretch: 'Stretch',
    dense_stars: 'Seconda separazione', neutralize: 'Neutralizza il fondo',
    stellar_balance: 'Bilancia sulle stelle', deconvolution: 'Deconvoluzione adattiva'
  };
  function element(tag, cls, text) {
    const node = document.createElement(tag);
    node.className = 'sc-' + cls;
    if (text !== undefined) node.textContent = text;
    if (tag === 'button') node.type = 'button';
    return node;
  }
  const aria = (node, title) => node.setAttribute('aria-label', title);
  const get = (o, key) => key.split('.').reduce((value,k) => value == null ? undefined : value[k], o);
  const clamp = (x, min, max) => Math.min(max, Math.max(min, x));
  const round = x => Math.round(1000*x)/1000;
  function put(options, key, value) {
    const [section, param, index] = key.split('.');
    if (!param) {
      options[section] = value;
      return;
    }
    const block = {...options[section]};
    if (index !== undefined) {
      block[param] = (block[param] || knots).slice();
      block[param][index] = value;
    } else block[param] = value;
    options[section] = block;
  }

  class SkyControls {
    constructor(container, callbacks) {
      this.root = container;
      this.root.classList.add('sc-controls');
      this.callbacks = callbacks;
      this.memory = {};
      this.updates = [];
    }
    show(tab, recipe, fields, defaults, reset = false) {
      if (this.close) this.close();
      const language = window.SkyI18n?.language || 'it';
      if (language !== this.language) {
        this.language = language;
        // Localise the text only. Sliders and saved recipes always use numbers.
        this.decimal = new Intl.NumberFormat(language, {numberingSystem:'latn'})
          .formatToParts(1.5).find(part => part.type === 'decimal').value;
      }
      if (this.tab) this.memory[this.tab].top = this.root.scrollTop;
      if (reset) this.memory = {};
      this.tab = tab;
      this.recipe = recipe;
      this.defaults = defaults || {};
      this.fields = new Map(fields.map(field => [field.key,field]));
      const state = this.memory[tab] || (this.memory[tab] = {top: 0, group: 0, channel: 0});
      const all = groups[tab].map(([name, rows, hint, phase]) => [name,
        tab === 'curves' ? rows : rows.map(item => this.resolve(item)).filter(Boolean), hint && t(hint), phase]
      ).filter(([,rows]) => rows.length);
      const render = index => {
        if (this.close) this.close();
        this.updates = [];
        body.replaceChildren();
        const [,rows,hint,phase] = all[index];
        if (tab === 'curves') this.curves(body, rows, state);
        else {
          rows.forEach(item => this.row(body, item));
          if (hint) {
            const note = element('p', 'note', hint);
            body.append(note);
            if (phase) this.updates.push(() => {
              const inactive = this.recipe.options[phase] === false;
              note.classList.toggle('sc-inactive', inactive);
              note.textContent = inactive ? t(phase === 'gradient' ?
                'Il gradiente è disattivato. Attivalo per applicare le regolazioni.' :
                'La deconvoluzione è disattivata. Attivala per applicare queste regolazioni.') : hint;
            });
          }
        }
        this.refresh();
      };
      this.root.replaceChildren();
      const body = element('div', 'body');
      state.group = Math.min(state.group, all.length - 1);
      const nav = this.buttons(this.root, all.map(g => g[0]), state.group, 'Regolazioni', i => {
        state.group = i;
        render(i);
        this.root.scrollTop = 0;
      });
      this.root.append(body);
      render(state.group);
      nav.scrollLeft = state.left || 0;
      nav.addEventListener('scroll', () => { state.left = nav.scrollLeft; });
      this.root.scrollTop = state.top;
    }
    resolve(item) {
      if (typeof item !== 'string') return item;
      const field = this.fields.get(item);
      if (!field) return null;
      const label = labels[item] || field.title.replace(' (%)','');
      if (field.type === 'switch') return {key:item, type:'switch', label, title:field.title, initial:!!field.value};
      return {...percent(item, label, Number(field.value)), title:field.title};
    }
    display(value) {
      return String(value).replace('.', this.decimal);
    }
    refresh() {
      this.updates.forEach(fn => fn());
    }
    read(item, defaults = false) {
      const current = get(defaults ? this.defaults : this.recipe.options, item.key);
      if (current == null) return item.initial;
      return item.factor ? round(current*item.factor) : current;
    }
    limits(item) {
      const [layer,key,index] = item.key.split('.');
      const block = this.recipe.options[layer] || {};
      if (index !== undefined) {
        const curve = block[key] || knots;
        return [(curve[+index-1] || 0) + 1, (curve[+index+1] || 255) - 1];
      }
      if (key === 'black') return [0, (block.white == null ? 255 : block.white)-1];
      if (key === 'white') return [(block.black || 0)+1,255];
      return [item.min,item.max];
    }
    change(item, value) {
      if (item.factor) value = round(clamp(value, ...this.limits(item)));
      if (value === this.read(item)) return;
      put(this.recipe.options, item.key, item.factor ? value/item.factor : value);
      this.refresh();
      this.callbacks.input();
    }
    buttons(parent, labels, selected, title, action, cls='groups') {
      const list = element('div', cls);
      list.setAttribute('role','group');
      aria(list, t(title));
      labels.forEach((text,i) => {
        const btn = element('button','choice',t(text));
        btn.setAttribute('aria-pressed',String(i===selected));
        btn.addEventListener('click', () => {
          Array.from(list.children).forEach(b => b.setAttribute('aria-pressed',String(b===btn)));
          const center = btn.getBoundingClientRect().left-list.getBoundingClientRect().left;
          list.scrollLeft += center - (list.clientWidth-btn.offsetWidth)/2;
          action(i);
        });
        list.append(btn);
      });
      parent.append(list);
      return list;
    }
    row(parent,item) {
      const caption = t(item.label, item.params);
      const title = item.title ? t(item.title) : caption;
      const row = element('div','row');
      const label = element('span','name',caption);
      if (item.title) label.title = title;
      const input = element(item.type==='blend' ? 'select' : 'input', item.type || 'slider');
      input.dataset.key = item.key;
      aria(input,title);
      parent.append(row);
      row.append(label,input);
      if (item.type) {
        row.classList.add('sc-wide');
        if (item.type === 'blend') {
          input.add(new Option(t('Addizione'),'add'));
          input.add(new Option(t('Scherma'),'screen'));
        } else {
          input.type = 'checkbox';
          input.setAttribute('role','switch');
          label.addEventListener('click', () => input.click());
        }
        const attr = item.type==='blend' ? 'value' : 'checked';
        input.addEventListener('change', () => {
          this.change(item,input[attr]);
          this.callbacks.commit();
        });
        this.updates.push(() => { input[attr] = this.read(item); });
        return;
      }
      input.type = 'range';
      input.step = String(item.step);
      const value = element('button','value');
      row.append(value);
      this.updates.push(() => {
        const current = this.read(item);
        const [min,max] = this.limits(item);
        // Avoid resetting the native range while WebKit is tracking a touch.
        if (input.min !== String(min)) input.min = String(min);
        if (input.max !== String(max)) input.max = String(max);
        if (input.value !== String(current)) input.value = String(current);
        const anchor = min < 0 && max > 0 ? 0 : min;
        const percent = v => ((v-min)/Math.max(max-min,1.e-6))*100+'%';
        input.style.setProperty('--sc-from',percent(Math.min(anchor,current)));
        input.style.setProperty('--sc-to',percent(Math.max(anchor,current)));
        const shown = item.key==='advanced.sky_target' && current===0 ? t('Auto') :
          this.display(item.step===.01 ? current.toFixed(2) : current) + item.unit;
        value.textContent = shown;
        value.classList.toggle('sc-edited', current!==this.read(item,true));
        aria(value,t('Modifica {title}, {value}', {title, value:shown}));
        input.setAttribute('aria-valuetext',shown);
      });
      let moved = false;
      const readSlider = () => {
        if (!input.isConnected) return;
        const before = this.read(item);
        const n = Number(input.value);
        this.change(item,item.factor === 100 ? Math.round(n*10)/10 : n);
        if (before !== this.read(item)) moved = true;
      };
      const finish = () => {
        if (!moved) return;
        moved = false;
        if (input.isConnected) this.callbacks.commit();
      };
      input.addEventListener('input', readSlider);
      // Returning to the starting value or scrolling may omit 'change'.
      for (const event of ['pointerup','pointercancel','lostpointercapture','touchend','touchcancel','blur'])
        input.addEventListener(event, finish, {passive:true});
      // Percentage values can start at fractional profile settings. Keep
      // those exact, while allowing useful steps on a hardware keyboard.
      if (item.factor === 100) input.addEventListener('keydown', e => {
        const step = {ArrowRight:1,ArrowUp:1,ArrowLeft:-1,ArrowDown:-1}[e.key];
        if (!step) return;
        e.preventDefault();
        this.change(item,this.read(item)+step*(e.shiftKey ? .1 : 1));
        this.callbacks.commit();
      });
      input.addEventListener('change', () => {
        readSlider();
        finish();
      });
      value.addEventListener('click',() => this.precise(row,item,value,caption,title));
    }
    precise(row,item,button,caption,title) {
      if (this.close) this.close();
      const box = element('div','exact');
      const [low,high] = this.limits(item);
      const original = this.read(item);
      const neutral = clamp(this.read(item,true),low,high);
      const text = element('input','number');
      text.type = 'text';
      text.inputMode = item.step === 1 ? 'numeric' : 'decimal';
      text.enterKeyHint = 'done';
      text.value = this.display(original);
      text.autocomplete = 'off';
      aria(text,title);
      const info = element('span','interval', caption + '  ·  ' + this.display(low)+' … '+this.display(high)+item.unit);
      info.setAttribute('aria-live','polite');
      box.append(info);
      const controls = element('div','entry');
      box.append(controls);
      const action = (caption,title,fn) => {
        const key = element('button','key',caption);
        aria(key,title);
        key.title = title;
        key.onclick = fn;
        controls.append(key);
      };
      const close = () => {
        this.close = null;
        row.hidden = false;
        box.remove();
      };
      this.close = close;
      const accept = n => {
        this.change(item,n);
        close();
        button.focus({preventScroll:true});
        this.callbacks.commit();
      };
      const submit = () => {
        const raw = text.value.trim().replace(this.decimal,'.').replace(',','.');
        const n = Number(raw);
        if (!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/.test(raw) || n<low || n>high ||
            Math.abs(n/item.step - Math.round(n/item.step)) > 1.e-6) {
          text.setAttribute('aria-invalid','true');
          info.textContent = t('Da {low} a {high} · passo {step}', {
            low:this.display(low), high:this.display(high), step:this.display(item.step)
          });
          text.focus();
          return;
        }
        accept(n);
      };
      controls.append(text);
      if (low<0) action('±',t('Inverti segno'),() => {
        text.value = text.value.startsWith('-') ? text.value.slice(1) : '-'+text.value;
        text.focus();
      });
      action('↺',t('Ripristina {value}', {value:this.display(neutral) + item.unit}),() => accept(neutral));
      action('×',t('Annulla'),() => { close(); button.focus({preventScroll:true}); });
      action(t('OK'),t('Conferma'),submit);
      text.addEventListener('keydown', e => {
        if (e.key==='Enter' || e.key==='Escape') {
          e.preventDefault();
          if (e.key==='Enter') submit(); else { close(); button.focus({preventScroll:true}); }
        }
      });
      text.addEventListener('input', () => text.removeAttribute('aria-invalid'));
      row.after(box);
      row.hidden = true;
      text.focus();
      text.select();
    }
    curves(parent, prefix, state) {
      const area = element('div','curve');
      const select = i => {
        if (this.close) this.close();
        this.updates = [];
        state.channel = i;
        area.replaceChildren();
        const key = prefix + '.' + channels[i];
        const rows = knots.map((x,j) => ({
          ...constant(key+'.'+j, 'Ingresso {level}', 1, 254, x, ''), params:{level:x}
        }));
        this.plot(area, key, rows, colors[i]);
        rows.forEach(item => this.row(area,item));
        const reset = element('button','reset',t('Ripristina curva {channel}', {channel:t(names[i])}));
        reset.addEventListener('click',() => {
          if (this.close) this.close();
          const values = get(this.defaults,key) || knots;
          put(this.recipe.options,key,values.slice());
          this.refresh();
          this.callbacks.input();
          this.callbacks.commit();
        });
        area.append(reset);
        if (prefix !== 'finish') {
          area.append(element('h3','sub',t('Livelli')));
          levels(prefix).forEach(item => this.row(area,item));
        }
        this.refresh();
      };
      const buttons = this.buttons(parent,names,state.channel,'Canale',select,'channels');
      Array.from(buttons.children).forEach((el,i) => el.style.setProperty('--sc-ink',colors[i]));
      parent.append(area);
      select(state.channel);
    }
    plot(parent, key, rows, color) {
      const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
      svg.setAttribute('class','sc-plot');
      svg.setAttribute('viewBox','-10 -8 275 144');
      svg.setAttribute('preserveAspectRatio','none');
      svg.setAttribute('aria-hidden','true'); // Equivalent sliders follow the chart.
      parent.append(svg);
      const draw = (type,atts) => {
        const node = document.createElementNS(svg.namespaceURI,type);
        Object.keys(atts).forEach(k => node.setAttribute(k,atts[k]));
        svg.append(node);
        return node;
      };
      draw('path',{d: 'M0 0H255V127.5H0Z M0 32H255 M0 64H255 M0 96H255 M64 0V127.5 M128 0V127.5 M192 0V127.5',
        fill:'none',stroke:'var(--edge)','stroke-width':.8});
      draw('line',{x1:0,y1:127.5,x2:255,y2:0,stroke:'var(--dim)','stroke-dasharray':'3 5'});
      const curve = draw('path',{stroke:color,fill:'none','stroke-width':2.3,'vector-effect':'non-scaling-stroke'});
      const handles = knots.map(x => draw('circle',{cx:x,r:5,stroke:'var(--bg)','stroke-width':1.5,fill:color}));
      this.updates.push(() => {
        // Same harmonic-mean tangents as the Python engine. Convert each
        // monotone cubic Hermite segment to its exact SVG cubic Bézier.
        const x = [0,...knots,255];
        const p = get(this.recipe.options,key) || knots;
        const y = [127.5,...p.map(v => (255-v)/2),0];
        const slopes = x.slice(1).map((right,i) => (y[i+1]-y[i])/(right-x[i]));
        const m = [slopes[0],...slopes.slice(1).map((s,i) => 2*s*slopes[i]/(s+slopes[i])),slopes[4]];
        let path = 'M0 127.5';
        for (let j=0;j<5;j++) {
          const dx = (x[j+1]-x[j])/3;
          path += ' C'+(x[j]+dx)+' '+(y[j]+m[j]*dx)+' '+(x[j+1]-dx)+' '+(y[j+1]-m[j+1]*dx)+' '+x[j+1]+' '+y[j+1];
        }
        curve.setAttribute('d',path);
        handles.forEach((circle,j) => circle.setAttribute('cy',y[j+1]));
      });
      let drag = null;
      const move = event => {
        if (!drag || drag.id!==event.pointerId) return;
        const y = (event.clientY-drag.rect.top)*144/drag.rect.height-8;
        this.change(drag.item,Math.round(255-2*y));
      };
      svg.addEventListener('pointerdown',event => {
        if (drag || event.button!==0) return;
        const rect = svg.getBoundingClientRect();
        const x = (event.clientX-rect.left)*275/rect.width-10;
        const near = knots.reduce((a,b) => Math.abs(x-b)<Math.abs(x-a) ? b : a);
        drag = {rect, id:event.pointerId, item:rows[knots.indexOf(near)]};
        svg.setPointerCapture(event.pointerId);
        move(event);
      });
      const stop = event => {
        if (drag && drag.id===event.pointerId) {
          drag = null;
          this.callbacks.commit();
        }
      };
      svg.addEventListener('pointermove',move);
      svg.addEventListener('lostpointercapture',stop);
      svg.addEventListener('pointerup',stop);
      svg.addEventListener('pointercancel',stop);
    }
  }
  window.SkyControls = SkyControls;
})();
