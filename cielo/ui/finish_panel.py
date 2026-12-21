"""Rifinitura facoltativa dopo lo sviluppo. Nessun import di iOS all'avvio."""

from cielo.i18n import tr, get_language
from cielo.api import finish_settings, finish_thumbnail, finish_plot, preview_bytes, noise_options


class _FinishDraft:
    """One independent edit, shared by the sliders and the numeric fallback."""
    channels = ('rgb', 'red', 'green', 'blue')
    titles = ('RGB', 'Rosso', 'Verde', 'Blu')

    def __init__(self, options):
        self.original = options
        self.tone = finish_settings(options.get('finish'))
        self.start_amount = round(100 * options.get('noise_amount', 1.))
        self.amount = self.start_amount
        enabled = noise_options(dict(options, noise_amount=1.))
        self.has_noise = any(enabled.get(k) for k in ('denoise_luma','denoise_chroma','sky_cleanup'))

    def reset(self):
        self.tone = finish_settings()
        self.amount = 100

    def rows(self, page):
        """Return label, low, high, current in integer slider units."""
        t = self.tone
        if page == 'noise':
            return [('Riduzione del rumore', 0, 100, self.amount)]
        if page == 'levels':
            return [('Punto di nero', 0, t['white']-1, t['black']),
                    ('Gamma', 50, 200, round(100*t['gamma'])),
                    ('Punto di bianco', t['black']+1, 255, t['white']),
                    ('Contrasto globale', -100, 100, t['contrast'])]
        values = [0] + t[page] + [255]
        return [(tr('Ingresso {}   →').format(x), values[i]+1, values[i+2]-1, values[i+1])
                for i,x in enumerate(finish_settings()['rgb'])]

    def set_value(self, page, index, value):
        _, lo, hi, _ = self.rows(page)[index]
        value = max(lo, min(hi, round(value)))
        if page == 'noise':
            self.amount = value
        elif page == 'levels':
            key = ('black', 'gamma', 'white', 'contrast')[index]
            self.tone[key] = value/100. if key == 'gamma' else value
        else:
            self.tone[page][index] = value

    def result(self):
        changed = dict(self.original)
        if self.amount == 100:
            changed.pop('noise_amount', None)
        else:
            changed['noise_amount'] = self.amount/100.
        if self.tone == finish_settings():
            changed.pop('finish', None)
        else:
            changed['finish'] = finish_settings(self.tone)
        return changed

    def noise_text(self):
        opts = noise_options(self.result())
        values = [(label, opts[k]) for k,label in (
            ('denoise_luma','Luminanza'), ('denoise_chroma','Colore'),
            ('sky_cleanup','Fondo')) if k in opts]
        return '   ·   '.join('{} {:.1f}%'.format(tr(label),100*v).replace('.', ',' if get_language() == 'it' else '.')
                            for label,v in values)

    @staticmethod
    def formatted(page, i, value):
        if page == 'levels' and i == 1:
            return '{:.2f}'.format(value/100.).replace('.', ',' if get_language() == 'it' else '.')
        if page == 'levels' and i == 3:
            return '{:+d}'.format(value)
        return str(value) + ('%' if page == 'noise' else '')


def _finish_show(views, draft):
    """Native Pythonista panel. Expensive processing runs only after dismissal."""
    import ui

    mix = getattr(draft,'mixer',False)
    develop = mix and draft.develop

    def native(image):
        return ui.Image.from_data(preview_bytes(image), 1.)

    class Panel(ui.View):
        def __init__(self):
            self.ready = False
            self.frame = (0,0,390,780)
            self.name = tr(getattr(draft,'title','Rifinitura'))
            self.background_color = '#0c111a'
            self.accepted = False
            self.error = None
            self.before = False
            self.centre = False
            self.canvas = ui.ScrollView()
            self.canvas.background_color = self.background_color
            self.add_subview(self.canvas)
            def add(widget):
                self.canvas.add_subview(widget)
                return widget

            def label(size=14):
                item = ui.Label()
                item.font = ('<system>',size)
                item.text_color = '#edf3fc'
                return add(item)

            def button(text, fn, parent):
                item = ui.Button()
                item.title = tr(text)
                item.tint_color = '#91e6dc'
                item.font = ('<system-bold>',14)
                item.action = fn
                parent.add_subview(item)
                return item

            def tabs(titles):
                item = ui.SegmentedControl()
                item.segments = [tr(label) for label in titles]
                item.selected_index = 0
                item.action = self.changed
                item.background_color = '#a6bacc'
                item.tint_color = '#21666c'
                item.corner_radius = 8
                return add(item)

            self.photo = ui.ImageView()
            self.photo.content_mode = ui.CONTENT_SCALE_ASPECT_FIT
            self.photo.background_color = '#05070b'
            self.add_subview(self.photo)
            self.toggle = button('Prima dei toni',self.compare,self)
            self.zoom = button('Dettaglio',self.detail,self)
            self.tabs = tabs(draft.tab_names if mix else ['Livelli','Curve']+(['Rumore'] if draft.has_noise else []))
            self.tabs.name = 'finish_tabs'
            self.channel = tabs(draft.blend_names if mix else list(draft.titles))
            self.channel.name = 'finish_channel'
            if mix:
                self.channel.selected_index = draft.subtabs(0)[1]
            self.plot = add(ui.ImageView())
            self.plot.content_mode = ui.CONTENT_SCALE_TO_FILL
            self.plot.corner_radius = 8
            self.message = label(13)
            self.message.number_of_lines = 0
            self.message.text_color = '#bcd0e2'
            self.tools = []
            for i in range(4):
                title = label()
                minus = button('−',self.adjust,self.canvas)
                plus = button('+',self.adjust,self.canvas)
                minus.font = plus.font = ('<system-bold>',20)
                bar = add(ui.Slider())
                bar.continuous = False
                bar.action = self.adjust
                bar.tint_color = '#65d4c8'
                for item, prefix in ((bar,'s'),(minus,'m'),(plus,'p')):
                    item.name = prefix+str(i)
                self.tools.append((title,minus,bar,plus))
            self.cancel = button('Annulla',self.dismiss,self)
            self.cancel.name = 'cancel_finish'
            self.reset = button('Ripristina',self.restore,self)
            self.apply = button('Applica',self.dismiss,self)
            self.apply.name = 'accept_finish'
            self.apply.background_color = '#81e1d3'
            self.apply.tint_color = '#082a2d'
            self.apply.corner_radius = 10
            self.reset.tint_color = '#d4dae4'
            self.ready = True
            self.refresh()

        def page(self):
            if mix:
                return max(0,self.tabs.selected_index),max(0,self.channel.selected_index)
            if self.tabs.selected_index == 1:
                return draft.channels[max(0,self.channel.selected_index)]
            return 'noise' if self.tabs.selected_index == 2 else 'levels'

        def layout(self):
            if not getattr(self,'ready',False):
                return
            w,h = self.width,self.height
            if w < 220 or h < 175:
                return
            side = (w > 620 and h < 570) or w >= 820
            margin = 44 if w > h else 12
            col = min(480,w*.48-margin) if side else w-2*margin
            left = w-col-margin if side else margin
            top = 6 if side else min(h*.42,max(133,h-476))
            foot = h-70
            pw = left-2*margin if side else col
            ph = (foot if side else top)-45
            self.photo.frame = (margin,4,pw,max(ph,40))
            self.toggle.frame = (margin,ph+4,pw/2,40)
            self.zoom.frame = (margin+pw/2,ph+4,pw/2,40)
            self.canvas.frame = (left,top,col,max(48,foot-top-6))
            self.tabs.frame = (0,0,col,34)
            curves = not self.channel.hidden
            denoise = self.page() == 'noise'
            self.channel.frame = (0,42,col,32)
            pos = 74 if curves else 34
            self.plot.frame = (0,pos+7,col,74)
            if not denoise and not mix:
                pos += 84
            visible = len(draft.rows(self.page())) if mix else (1 if denoise else 4)
            for i,(title,minus,bar,plus) in enumerate(self.tools):
                title.frame = (6,pos+4,col-12,19)
                minus.frame = (0,pos+19,40,40)
                bar.frame = (43,pos+20,col-86,38)
                plus.frame = (col-40,pos+19,40,40)
                if i < visible:
                    pos += 58
            text_height = 164 if denoise else (84 if develop else 54)
            self.message.frame = (5,pos+2,col-10,text_height)
            self.canvas.content_size = (col,pos+text_height+8)
            bw = col/3.
            for i,item in enumerate((self.cancel,self.reset,self.apply)):
                item.frame = (left+bw*i,foot,bw-3,42)

        def refresh(self):
            page = self.page()
            curve = mix or page in draft.channels
            rows = draft.rows(page)
            self.channel.hidden = page[0]!=1 if develop else not curve
            self.plot.hidden = mix or page == 'noise'
            for i,(title,minus,bar,plus) in enumerate(self.tools):
                for item in self.tools[i]:
                    item.hidden = i >= len(rows)
                if i >= len(rows):
                    continue
                text,lo,hi,val = rows[i]
                title.text = '{}   {}'.format(tr(text),draft.formatted(page,i,val))
                minus.enabled, plus.enabled, bar.touch_enabled = val>lo, val<hi, hi>lo
                bar.value = (val-lo)/max(1,hi-lo)
            if mix:
                self.toggle.title = tr('Dopo') if self.before else tr('Prima')
                self.zoom.title = tr('Campo intero') if self.centre else tr('Dettaglio')
                self.message.text = (tr('Anteprima indicativa. Controlla il risultato a piena scala dopo Applica.')
                    if page!=(2,2) else tr('Spike artificiali sulle stelle più luminose. Anteprima indicativa.'))
                if develop:
                    self.toggle.title = tr('Finale') if self.before else tr('Diffuso')
                    self.message.text = tr('Vista attuale. Ricalcolo con Applica. ')+tr(draft.hints[page[0]])
                self.photo.image = native(draft.preview(views,int(self.centre),self.before))
                self.layout()
                return
            pending = draft.start_amount != draft.amount
            note = tr('Rumore in attesa di Applica.') if pending else ''
            if page == 'noise':
                self.message.text = (draft.noise_text()+tr('\n\n100% mantiene i valori scelti. '
                    'Prova 90% per i veli deboli. A 0% spegni la riduzione dedicata.\n\n'
                    'Il rumore si aggiorna con Applica. Verifica poi in Anteprima finale.'))
            else:
                hint = (tr('I quattro cursori cambiano l’uscita della curva.') if curve else
                        tr('Gamma sopra 1 schiarisce i mezzitoni.'))
                if not curve and not pending:
                    # Use input samples for clipping warnings. The boundaries
                    # are shared by all three channels.
                    hist = views[int(self.centre)].histogram()
                    low, high = draft.tone['black'],draft.tone['white']
                    dark = sum(sum(hist[k:k+low+1]) for k in (0,256,512))
                    light = sum(sum(hist[k+high:k+256]) for k in (0,256,512))
                    unit = 100./sum(hist)
                    note = tr('RGB a nero {:.2f}%  ·  a bianco {:.2f}%').format(
                        dark*unit,light*unit).replace('.', ',' if get_language() == 'it' else '.')
                self.message.text = hint+'\n'+note
            self.toggle.title = tr('Dopo i toni') if self.before else tr('Prima dei toni')
            self.zoom.title = tr('Campo intero') if self.centre else tr('Dettaglio')
            sample = views[int(self.centre)]
            current = sample if self.before else finish_thumbnail(sample,draft.tone)
            self.photo.image = native(current)
            if not self.plot.hidden:
                self.plot.image = native(finish_plot(sample,draft.tone,page if curve else None))
            self.layout()

        def changed(self, sender):
            try:
                if getattr(sender,'name','') == 'finish_tabs':
                    self.canvas.content_offset = (0,0)
                    if mix:
                        titles,index = draft.subtabs(self.page()[0])
                        self.channel.segments = [tr(label) for label in titles]
                        self.channel.selected_index = index
                elif mix and getattr(sender,'name','') == 'finish_channel':
                    if not develop and self.page()[0]==0:
                        draft.change_blend(self.page()[1])
                        self.before = False
                self.refresh()
            except Exception as error:
                self.error = error
                self.close()

        def adjust(self,sender):
            index = int(sender.name[1:])
            page = self.page()
            _,lo,hi,was = draft.rows(page)[index]
            kind = sender.name[0]
            value = lo+sender.value*(hi-lo) if kind == 's' else was+(1 if kind == 'p' else -1)
            draft.set_value(page,index,value)
            self.before = False
            self.changed(sender)

        def restore(self,sender):
            draft.reset()
            if mix and self.page()[0]==0:
                self.channel.selected_index = 0
            self.before = False
            self.changed(sender)

        def compare(self,sender):
            self.before = not self.before
            self.changed(sender)

        def detail(self,sender):
            self.centre = not self.centre
            self.changed(sender)

        def dismiss(self,sender):
            self.accepted = sender.name == 'accept_finish'
            self.close()

    view = Panel()
    try:
        view.present('full_screen', title_bar_color='#0c111a', title_color='#edf3fc')
        view.wait_modal()
        if view.error is not None:
            raise view.error
        return draft.result() if view.accepted else None
    finally:
        if view.on_screen:
            view.close()
        # Do not keep images alive via the control-action references.
        for child in list(view.subviews) + list(view.canvas.subviews):
            try:
                if hasattr(child,'action'):
                    child.action = None
            except (TypeError, AttributeError, ValueError):
                pass
        try:
            view.photo.image = view.plot.image = None
        except (TypeError, AttributeError, ValueError):
            pass
