"""Confronta tutti gli automatici con la 2.4.5 e gli adattivi anche con i moduli."""
import argparse
from contextlib import redirect_stdout
from hashlib import sha256
from importlib import import_module
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image
from cielo import api
from tests.reference import Cielo_DWARF_v2_4_5 as reference
from tools.build import artifact


ADAPTIVE = 'Emissione adattiva'
LEGACY = 'Nebulosa intensa'


def check_file(app, src, manual=False):
    row = _check_session(app, src)
    if row['profile'] == ADAPTIVE:
        # Esegui lo stesso file dall'inizio scegliendo a mano il profilo classico.
        original = _check_session(app, src, explicit=LEGACY)
        assert original['analysis'] == row['analysis']
        assert original['size'] == row['size']
        row['legacy_explicit'] = {key: original[key] for key in
                                  ('profile', 'same_as_245', 'diary_verified', 'sha256')}
    elif manual:
        # Mantieni anche la prova storica con l'interruttore manuale.
        original = _check_session(app, src, automatic=False)
        assert original['analysis'] == row['analysis']
        assert original['profile'] == row['profile']
        row['manual'] = {key: original[key] for key in
                         ('manual_balance_steps', 'applied', 'sample_count', 'same_as_245',
                          'diary_verified', 'sha256')}
    return row


def _check_session(app, src, explicit=None, automatic=True):
    balance_steps = []
    products_selected = False

    def choose(title, items, **kwargs):
        nonlocal products_selected
        if title == 'Regolazioni':
            assert not automatic
            off = 'No · Bilancia i colori sulle stelle'
            on = 'Sì · Bilancia i colori sulle stelle'
            if on in items and not balance_steps:
                balance_steps.append('off')
                return on
            if off in items:
                assert 'on' not in balance_steps
                balance_steps.append('on')
                return off
        if title in ('Regolazioni', 'Prodotti da salvare'):
            assert (title == 'Prodotti da salvare') == automatic
            for label in ('No · Salva anche i due livelli', 'No · Salva confronto prima/dopo'):
                if label in items:
                    return label
            assert 'Applica' in items
            return 'Applica'
        if title == 'Profilo iniziale':
            assert items[0].startswith('★ '), items
            if explicit:
                assert automatic and ADAPTIVE in items[0] and explicit in items
                return explicit
            return items[0]
        if title in ('Lettura TIFF a 16 bit', 'Come è stato salvato il FITS?'):
            assert items[0].startswith('Auto'), items
            return items[0]
        if title == 'Verifica ed esporta' and automatic and not products_selected:
            products_selected = True
            assert 'Scegli prodotti da salvare' in items
            return 'Scegli prodotti da salvare'
        response = {'Skycrome · Per i TIFF scegli File': 'File',
                    'Modalità di elaborazione': 'Automatico' if automatic else 'Personalizza',
                    'Verifica ed esporta': 'Conserva solo in Pythonista'}[title]
        assert response in items
        return response

    def unexpected(*args, **kwargs):
        raise AssertionError('Accesso imprevisto alla rete o al sistema iOS')

    ios = dict(dialogs=SimpleNamespace(pick_document=lambda types: str(src),list_dialog=choose,form_dialog=unexpected),
               console=SimpleNamespace(alert=unexpected))
    with tempfile.TemporaryDirectory() as tmp:
        with patch.object(Path, 'home', return_value=Path(tmp)), patch.dict(sys.modules, ios), \
                patch.object(app, '_IOS_SETTLE', 0), patch.object(app, 'annotate_online', unexpected), \
                patch.object(app, 'try_solve_field', wraps=app.try_solve_field) as local, \
                patch('urllib.request.urlopen', unexpected), redirect_stdout(io.StringIO()):
            app.run_ios()
            local.assert_called_once()
        folder = Path(tmp)/'Documents'/'Skycrome'
        diary = (folder/'diagnostica.log').read_text(encoding='utf-8')
        assert app.VERSION == api.VERSION
        assert ' | INIZIO | Skycrome ' + app.VERSION + ' | Python ' in diary
        assert ' | FINE | ' in diary and ' | ERRORE | ' not in diary
        assert diary.count(' | ELABORAZIONE | ') == 1
        assert diary.count(' | COMPLETATA | ') == 1
        if balance_steps:
            events = ['PARAMETRO | stellar_balance=True', 'APPLICA | Regolazioni',
                      'CONFERMATE | Regolazioni · stellar_balance=True', 'ELABORAZIONE | ',
                      'DETTAGLIO | Bilanciamento stellare · misura', ' · campioni ', 'COMPLETATA | ']
            positions = [diary.index(event) for event in events]
            assert positions == sorted(positions)
        job, = (path for path in folder.iterdir() if path.is_dir() and path.name != 'Preset')
        data = json.loads((job/'elaborazione.json').read_text(encoding='utf-8'))
        ast = json.loads((job/'astrometria_locale.json').read_text(encoding='utf-8'))
        assert data['risultati']['version'] == app.VERSION
        active = data['input']
        assert (explicit or active['suggested_profile']) == data['profilo']
        assert data['modalita_iniziale'] == ('Automatico' if automatic else 'Personalizza')
        assert data['uscite']['layers'] and data['uscite']['compare']
        assert active['field_target'] == ast.get('target')
        adaptive = data['profilo'] == ADAPTIVE
        assert bool(data['opzioni'].get('adaptive_emission')) == adaptive
        mixed = bool(data['opzioni'].get('mixed_emission'))
        assert not mixed or adaptive
        baseline_app = api if adaptive else reference
        rgb, old = baseline_app.load_frame(str(src))
        old.update(baseline_app.read_hints(src))
        old, _ = baseline_app.analyze_frame(rgb, old, plate=ast)
        for key in ('linear','mosaic_estimate','suggested_profile','analysis'):
            assert active[key] == old[key], (src.name, key)
        if automatic:
            assert products_selected and not balance_steps
        profile = baseline_app.profiles_for(old)[data['profilo']]
        if not automatic and not profile.get('linear_mosaic'):
            assert balance_steps and balance_steps[-1] == 'on'
            profile['stellar_balance'] = True
        else:
            assert not balance_steps
        assert profile == data['opzioni'], (data['profilo'], 'Opzioni cambiate')
        def display(a):
            if data['uscite']['png16']:
                baseline_app.save_png16(a, str(Path(tmp)/'old.png'))
        result = baseline_app.process_frame(rgb, old, profile, progress=lambda s:None,
                                            plate=ast, display_sink=display)
        np.testing.assert_array_equal(np.asarray(result[0]),
                                      np.asarray(result[1], dtype=np.int16) + np.asarray(result[2]))
        compare = baseline_app.comparison_image(rgb, old, result[0], result[-1])
        digests = {}
        for label, baseline in zip(('finale','senza_stelle','stelle_ridotte','confronto'), (*result[:3],compare)):
            path, = job.glob('*_' + label + '.png')
            with Image.open(path) as image:
                assert image.size == baseline.size and image.mode == baseline.mode
                pixels = image.tobytes()
                assert pixels == baseline.tobytes(), (src.name,label)
                digests[label] = sha256(pixels).hexdigest()
        if data['uscite']['png16']:
            sixteen, = job.glob('*_sviluppo_16bit.png')
            assert sixteen.read_bytes() == (Path(tmp)/'old.png').read_bytes(), 'PNG 16 bit diverso'
            digests['png16'] = sha256(sixteen.read_bytes()).hexdigest()
        if adaptive:
            # Compare the same observation to the previous processor as well.
            raw, header = reference.load_frame(str(src))
            header.update(reference.read_hints(src))
            scan, _ = reference.analyze_frame(raw, header, plate=ast)
            assert scan['suggested_profile'] == ADAPTIVE
            assert scan['analysis'] == active['analysis']
            settings = reference.profiles_for(scan)[ADAPTIVE]
            assert settings == profile, (src.name, 'Profilo adattivo cambiato')
            def display_previous(a):
                if data['uscite']['png16']:
                    reference.save_png16(a, str(Path(tmp)/'previous.png'))
            previous = reference.process_frame(raw, scan, settings, progress=lambda s:None,
                                               plate=ast, display_sink=display_previous)
            before_after = reference.comparison_image(raw, scan, previous[0], previous[-1])
            for label, im in zip(('finale','senza_stelle','stelle_ridotte','confronto'),
                                 (*previous[:3], before_after)):
                assert sha256(im.tobytes()).hexdigest() == digests[label], (src.name, label, '2.4.5')
            if data['uscite']['png16']:
                assert sha256((Path(tmp)/'previous.png').read_bytes()).hexdigest() == digests['png16']
        return dict(file=src.name, version=app.VERSION, size=result[0].size, analysis=active['analysis'], profile=data['profilo'],
                    solver=ast.get('method','standard' if ast.get('status')=='solved' else None),
                    manual_balance_steps=balance_steps, applied=result[-1].get('stellar_balance_applied'),
                    sample_count=result[-1].get('stellar_balance_samples'),
                    mode=data['modalita_iniziale'], diary_verified=True, mixed_emission=mixed, same_as_245=True,
                    same_as_modules=True if adaptive else None, sha256=digests)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('images', type=Path, nargs='+')
    parser.add_argument('--json', type=Path)
    parser.add_argument('--modules', action='store_true')
    parser.add_argument('--manual', action='store_true',
                        help='Ripeti anche Personalizza per i profili non adattivi')
    args = parser.parse_args()
    app = import_module('cielo.ui.pythonista' if args.modules else artifact().stem)
    logs = []
    for src in args.images:
        row = check_file(app, src.resolve(), manual=args.manual)
        logs.append(row)
        a = row['analysis']
        print(src.name, a['target'] or '—', a['matches'], row['profile'], 'OK', flush=True)
    if args.json:
        args.json.write_text(json.dumps(logs, indent=2, ensure_ascii=False),encoding='utf-8')


if __name__ == '__main__':
    main()
