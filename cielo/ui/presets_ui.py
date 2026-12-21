"""Preset personali per il menu Verifica ed esporta di Pythonista."""

import unicodedata

from cielo.api import app_folder, example_settings, apply_preset, delete_preset, list_presets, preset_hints, save_preset


def presets_menu(options, info, choose, present, cancel_type, module=None):
    """Return a new draft only on explicit application. Other actions leave the frame alone."""
    import console

    back = 'Indietro'
    load = 'Applica preset'
    store = 'Salva regolazioni attuali'
    remove = 'Elimina preset'
    demo = 'Esempi 2.5.0'
    custom = 'Inserisci etichetta…'

    def alert(title, body, *buttons):
        return present(title,console.alert,title,body,*buttons,hide_cancel_button=True)

    def text(title, body):
        result = present(title,console.input_alert,title,body,'','OK')
        if result is None:
            raise cancel_type()
        return unicodedata.normalize('NFC',result.strip())

    def tag(title, default, choices):
        labels = list(dict.fromkeys([default]+choices+['Qualsiasi']))
        selected = choose(title, labels+[custom,back])
        if selected == back:
            raise cancel_type()
        return text(title,'Da 1 a 64 caratteri') if selected == custom else selected

    def summary(row):
        return '{}\n{} · {} · {}'.format(row['name'],row['telescope'],row['subject'],
                                        'Lineare' if row['linear'] else 'Sviluppata')

    def select(rows, title):
        labels = ['{} · {} · {} · {} · {}'.format(i+1, r['name'],r['telescope'],r['subject'],
                  'Lin.' if r['linear'] else 'Svil.') for i,r in enumerate(rows)]
        label = choose(title,labels+[back])
        if label == back:
            raise cancel_type()
        return rows[labels.index(label)]

    def save_current(rows):
        name = text('Nome preset','Salva le regolazioni di questo sviluppo')
        scope,subject = preset_hints(info)
        scope = tag('Telescopio',scope,['DWARF','Vespera'])
        subject = tag('Tipo di soggetto',subject,['Galassia','Nebulosa a emissione',
                      'Nebulosa a riflessione','Resto di supernova','Nebulosa planetaria',
                      'Nebulosa','Ammasso','Mosaico'])
        try:
            created = save_preset(options,info,name,scope,subject,module=module)
        except FileExistsError:
            key = tuple(s.casefold() for s in (name,scope,subject))
            existing = next((r for r in rows if r['linear']==bool(info.get('linear')) and
                            tuple(r[k].casefold() for k in ('name','telescope','subject'))==key),None)
            if not existing:
                raise
            if alert('Sostituire il preset?',summary(existing),'Annulla','Sostituisci') != 2:
                return
            created = save_preset(options,info,name,scope,subject,module=module,replace=existing)
        alert('Preset salvato',summary(created)+'\n\n'+app_folder().name+'/Preset','OK')

    try:
        action = choose('Preset personali',[load,store,demo,remove,back])
        if action == back:
            return None
        if action==demo:
            examples = {'NGC2264 · Cono':'Emissione adattiva',
                        'IC443 · Medusa':'Emissione adattiva',
                        'M33 · Triangolo':'Galassia / equilibrato',
                        'M42 · Orione':'Campo automatico su TIFF lineare'}
            selected = choose('Esempi 2.5.0',list(examples)+[back])
            if selected==back:
                return None
            note = ('Profilo usato nel confronto · '+examples[selected]+
                    '\n\nMantieni il tuo profilo. Sostituisci le regolazioni extra, '
                    'incluse curve, composizione e dosaggio del rumore?')
            if alert(selected,note,'Annulla','Applica')==2:
                return example_settings(options,selected.split()[0])
            return None
        warnings = []
        rows = list_presets(info,warnings=warnings)
        if warnings:
            alert('Preset ignorati','File danneggiati o incompatibili in {}/Preset ({}).'
                  .format(app_folder().name,len(warnings)),'Continua')
        if action == store:
            save_current(rows)
        elif not rows:
            alert('Nessun preset disponibile','Per crearne uno scegli Salva regolazioni attuali.','OK')
        elif action == remove:
            selected = select(rows,remove)
            if alert('Eliminare il preset?',summary(selected),'Annulla','Elimina') == 2:
                delete_preset(selected)
                alert('Preset eliminato',selected['name'],'OK')
        elif action == load:
            selected = select(rows,'Preset per questa immagine')
            message = (summary(selected)+'\n\nCompleto applica le regolazioni compatibili. '
                       'Solo extra mantiene i valori base e richiama rifiniture, '
                       'dosaggio rumore, composizione e controlli avanzati. '
                       'Restano attivi il profilo e il campo attuali.')
            choice = alert('Come applicarlo?',message,'Completo','Solo extra','Annulla')
            if choice in (1,2):
                return apply_preset(options,info,selected,module=module,extras_only=choice==2)
    except (cancel_type, KeyboardInterrupt):
        return None
    except (OSError,ValueError) as error:
        alert('Preset non disponibile',str(error),'OK')
    return None
