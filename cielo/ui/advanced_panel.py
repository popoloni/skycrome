"""Composizione e regolazioni per la UI classica. Nessun import di iOS a riposo."""
from cielo.i18n import tr
from cielo.api import ADVANCED_RANGES, advanced_settings, active_advanced, layer_preview


# The same rows serve touch editing, numeric entry and the accessibility fallback.
_MIX_PAGES = (
    ('Fusione', (
        ('Opacità', (('diffuse_opacity','Diffuso'),('stars_opacity','Stelle'),
                     ('protect_lights','Protezione alte luci'))),)),
    ('Diffuso', (
        ('Fondo', (('sky_target','Livello cielo · 0 automatico'),('sky_softness','Morbidezza del fondo'),
                   ('faint_lift','Segnale debole'),('highlights','Compressione alte luci'))),
        ('Contrasto', (('local_small','Dettagli piccoli'),('local_medium','Strutture medie'),
                       ('local_large','Strutture ampie'))))),
    ('Stelle', (
        ('Profilo', (('star_size','Diametro'),('star_light','Luminosità'),('halo_reduction','Riduzione aloni'),
                     ('protect_stars','Protezione stelle deboli'))),
        ('Colore', (('star_color','Saturazione stellare'),('star_temperature','Temperatura'),
                    ('star_tint','Tinta'))),
        ('Spike', (('spike_strength','Intensità artificiale'),('spike_length','Lunghezza'),
                   ('spike_angle','Angolo'),('spike_threshold','Soglia di luminosità'))))),
    ('Colore', (
        ('Generale', (('color_gain','Saturazione diffuso'),('vibrance','Vividezza'),
                      ('temperature','Temperatura'),('tint','Tinta'))),
        ('Caldi', (('sat_red','Rossi'),('sat_yellow','Gialli'),('sat_magenta','Magenta'),
                   ('red_hue','Tonalità rossi'))),
        ('Freddi', (('sat_green','Verdi'),('sat_cyan','Ciano'),('sat_blue','Blu'),
                    ('cyan_hue','Tonalità ciano'))),
        ('Verde', (('suppress_green','Riduzione verde in eccesso'),)))),
)
_DEVELOP_PAGES = (
    ('Rumore e veli deboli', (('preserve_faint','Protezione nebulosità debole'),
        ('preserve_texture','Conservazione trama'),('sky_denoise','Pulizia solo cielo'),
        ('noise_scale','Scala del rumore'))),
    ('Deconvoluzione', (('psf_scale','Scala PSF'),('ring_guard','Protezione anelli'),
        ('deconv_threshold','Soglia sul rumore'),('regularization','Regolarizzazione'))),
    ('Dettaglio multiscala', (('fine_detail','Fine'),('medium_detail','Medio'),
        ('large_detail','Ampio'))),
    ('Gradiente', (('grid_scale','Dimensione campioni'),('gradient_protect','Protezione emissione'))),
    ('Rilevamento stelle', (('star_threshold','Soglia di separazione'),)),
)


class _MixDraft:
    """Staged, reversible changes to the composition, never to the source image."""
    mixer = True
    develop = False
    title = 'Stelle e diffuso'
    tab_names = [name for name,_ in _MIX_PAGES]
    blend_names = ['Addizione','Scherma']

    def __init__(self,options,size,sources):
        self.original = options
        self.size = size
        self.sources = sources
        self.values = advanced_settings(options.get('advanced'))
        self.cache = {}

    def reset(self):
        for _,pages in _MIX_PAGES:
            for _,fields in pages:
                for key,_ in fields:
                    self.values[key] = ADVANCED_RANGES[key][2]
        self.values['blend'] = 'add'

    def subtabs(self, tab):
        if not tab:
            return self.blend_names, int(self.values['blend']=='screen')
        return [name for name,_ in _MIX_PAGES[tab][1]], 0

    def change_blend(self,index):
        self.values['blend'] = ('add','screen')[index]

    def fields(self,page):
        tab, sub = page
        return _MIX_PAGES[tab][1][sub if tab else 0][1]

    def rows(self,page):
        return [(name,*ADVANCED_RANGES[k][:2],self.values[k]) for k,name in self.fields(page)]

    def set_value(self,page,index,value):
        key = self.fields(page)[index][0]
        lo,hi,_ = ADVANCED_RANGES[key]
        self.values[key] = max(lo,min(hi,round(value)))

    def formatted(self,page,index,value):
        return _tuning_text(self.fields(page)[index][0],value)

    def result(self):
        return _with_tuning(self.original,self.values)

    def preview(self,views,index,before):
        # Cache only the two "Prima" thumbnails and the last edited thumbnail.
        opts = self.original if before else self.result()
        key = (index,tuple(sorted(opts.get('advanced',{}).items())))
        slot = index if before else 2
        if slot not in self.cache or self.cache[slot][0]!=key:
            self.cache[slot] = (key,layer_preview(views,index,self.size,self.sources,opts))
        return self.cache[slot][1]


class _DevelopDraft(_MixDraft):
    """The two displayed layers are references until the user applies changes."""
    develop = True
    title = 'Regolazioni avanzate'
    tab_names = ['Rumore','Dettagli','Fondo','Stelle']
    blend_names = ['Deconvoluzione','Scale']
    hints = ('Proteggi i veli deboli. Con rumore a zero questi controlli restano inattivi.',
             'La deconvoluzione richiede una PSF stimabile e intensità attiva.',
             'Un campione più grande segue variazioni più ampie.',
             'Una soglia più bassa include sorgenti deboli e può includere rumore.')

    def subtabs(self,tab):
        return self.blend_names,0

    def fields(self,page):
        tab, sub = page
        return _DEVELOP_PAGES[(0,1+sub,3,4)[tab]][1]

    def reset(self):
        for _,fields in _DEVELOP_PAGES:
            for key,_ in fields:
                self.values[key] = ADVANCED_RANGES[key][2]

    def preview(self,views,index,before):
        return views[int(before)][index]


def _with_tuning(options,values):
    changed = dict(options)
    knobs = active_advanced(values)
    if knobs:
        changed['advanced'] = knobs
    else:
        changed.pop('advanced',None)
    return changed


def _tuning_text(key,value):
    unit = '°' if key in ('spike_angle','red_hue','cyan_hue') else '%' if key!='sky_target' else '/255'
    return str(value)+unit


def advanced_menu(options,choose,present,cancel_type,mixer=False,linear=False,module=None,sliders=None):
    """Numeric editor, changes are committed only by the explicit Apply action."""
    import console
    values = advanced_settings(options.get('advanced'))
    pages = dict(_DEVELOP_PAGES)
    if mixer:
        pages = {tr(name)+' · '+tr(sub):fields for name,group in _MIX_PAGES for sub,fields in group}
    back = 'Indietro'

    def edit(key,title):
        lo,hi,neutral = ADVANCED_RANGES[key]
        current = values[key]
        steps = {'{:+d}   →   {}'.format(d,_tuning_text(key,current+d)):current+d
                 for d in (1,-1,5,-5,10,-10) if lo<=current+d<=hi}
        steps[tr('Ripristina')+' · '+_tuning_text(key,neutral)] = neutral
        item = choose(title,list(steps)+['Inserisci valore…',back])
        if item == back:
            return
        if item in steps:
            values[key] = steps[item]
            return
        message = tr('Valore intero da {} a {}').format(lo,hi)
        raw = present('Valore avanzato',console.input_alert,tr(title),message,str(current),'OK')
        if raw is None:
            return
        try:
            number = int(str(raw).strip())
            if not lo<=number<=hi:
                raise ValueError()
        except (ValueError,TypeError):
            present('Avviso valori',console.alert,tr('Valore fuori scala'),message,
                    tr('Correggi'),hide_cancel_button=True)
            return
        values[key] = number

    def commit():
        changed = _with_tuning(options,values)
        if mixer:
            return changed
        # A dormant stage must never start silently, especially on a JPEG.
        old = advanced_settings(options.get('advanced'))
        for index,switch,default,title,active in (
                ((1,2),'deconvolution',linear,'Deconvoluzione','Deconvoluzione'),
                ((3,),'gradient',True,'Gradiente','Fondo mosaico')):
            if not any(values[k]!=old[k] and values[k]!=ADVANCED_RANGES[k][2]
                       for i in index for k,_ in _DEVELOP_PAGES[i][1]):
                continue
            if not changed.get(switch,default):
                if module and module!=active:
                    present('Modulo disattivato',console.alert,tr(title),
                            tr('Il modulo scelto esclude questa fase. La regolazione resterà inattiva.'),
                            'OK',hide_cancel_button=True)
                    continue
                answer = present('Attivazione fase',console.alert,tr('{} disattivata').format(tr(title)),
                         tr('Attivare la fase per applicare le nuove regolazioni?'),
                         tr('Mantieni spenta'),tr('Attiva'),hide_cancel_button=True)
                if answer==2:
                    changed[switch] = True
        return changed

    while True:
        try:
            items = list(pages)
            blend = tr('Fusione')+' · '+tr('Scherma' if values['blend']=='screen' else 'Addizione')
            if mixer:
                items.insert(0,blend)
            elif sliders:
                items.insert(0,'Apri cursori')
            page = choose('Composizione numerica' if mixer else 'Regolazioni avanzate',
                          items+['Ripristina','Applica','Annulla'])
            if page=='Apri cursori':
                result = sliders(_with_tuning(options,values))
                if result is not None:
                    values = advanced_settings(result.get('advanced'))
                    return commit()
                continue
            if page=='Annulla':
                return None
            if page=='Applica':
                return commit()
            if page=='Ripristina':
                for fields in pages.values():
                    for key,_ in fields:
                        values[key] = ADVANCED_RANGES[key][2]
                if mixer:
                    values['blend'] = 'add'
                continue
            if page==blend:
                method = choose('Metodo di fusione',['Addizione','Scherma',back])
                if method!=back:
                    values['blend'] = 'add' if method=='Addizione' else 'screen'
                continue
        except (cancel_type,KeyboardInterrupt):
            return None
        while True:
            fields = pages[page]
            labels = [tr(title)+'   '+_tuning_text(k,values[k]) for k,title in fields]
            try:
                picked = choose(page,labels+[back])
                if picked==back:
                    break
                edit(*fields[labels.index(picked)])
            except (cancel_type,KeyboardInterrupt):
                break
