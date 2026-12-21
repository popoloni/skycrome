"""Confronta l'interfaccia Pythonista e le tavole con la 2.2.0, senza iOS o rete."""
import io
import json
import sys
import unittest
from contextlib import nullcontext
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs

import numpy as np
from PIL import Image

from tests.reference import Cielo_DWARF_v2_2_0 as old
from cielo import api as new
from cielo import presentation
from cielo.ui import pythonista as ui


def impostazioni(app, origine, scelte, modifiche=()):
    """Registra ogni finestra prima che le regolazioni modifichino il suo contenuto."""
    info = origine.copy()
    azioni = iter(scelte)
    risposte = iter(modifiche)
    eventi = []

    def elenco(title, items):
        eventi.append(('elenco', title, list(items)))
        risposta = next(azioni)
        if risposta is not None and risposta not in items:
            raise AssertionError((title, risposta, items))
        return risposta

    def forma(title, sections):
        eventi.append(('forma', title, deepcopy(sections)))
        campi = {f['key']: f['value'] for _, gruppo, _ in sections for f in gruppo}
        variazione = next(risposte, {})
        if variazione is None:
            return None
        if not variazione.keys() <= campi.keys():
            raise AssertionError('Regolazione mancante')
        campi.update(variazione)
        return campi

    def avviso(*args, **kwargs):
        eventi.append(('avviso', args, kwargs))
        return 1

    dialogs = SimpleNamespace(list_dialog=elenco)
    if app is old:
        dialogs.form_dialog = forma
        editor = nullcontext()
    else:
        editor = patch.object(app, '_ios_edit_fields', forma)
    moduli = {'dialogs': dialogs, 'console': SimpleNamespace(alert=avviso)}
    with patch.dict(sys.modules, moduli), patch.object(app, '_IOS_SETTLE', 0), editor, \
            patch.object(app, '_IOS_LAST_CLOSE', [0.]):
        try:
            esito = app._ios_initial_settings(info)
        except app._IOSCancelled:
            esito = 'annullato'
    if list(azioni) or list(risposte):
        raise AssertionError('Sequenza delle finestre incompleta')
    return eventi, info, esito


class Interfaccia(unittest.TestCase):
    def confronta(self, info, scelte, modifiche=()):
        atteso = impostazioni(old, info, scelte, modifiche)
        ottenuto = impostazioni(ui, info, scelte, modifiche)
        self.assertEqual(ottenuto, atteso)
        return ottenuto

    def test_profili_e_regolazioni(self):
        for info, scelta, lineare in (
            (dict(format='JPEG', bits=8), [], False),
            (dict(format='PNG', bits=16), [], False),
            (dict(format='FITS', bits=-32), ['Stack lineare, prima dello stretch'], True),
            (dict(format='FITS', bits=16), ['Ha già uno stretch'], False),
            (dict(format='TIFF', bits=16, linear=True), ['Già sviluppato, con stretch'], False),
            (dict(format='TIFF', bits=16, linear=False), ['Stack lineare, prima dello stretch'], True),
            (dict(format='TIFF', bits=16, linear=True, field_target='M45'),
             ['Auto · stack lineare'], True),
        ):
            profili = old._profiles_for(dict(info, linear=lineare))
            self.assertEqual(new._profiles_for(dict(info, linear=lineare)), profili)
            for nome in profili:
                for modo in ('Automatico', 'Personalizza'):
                    with self.subTest(info=info, profilo=nome, modo=modo):
                        self.confronta(info, scelta + [nome, modo])

    def test_moduli_singoli(self):
        for nome, info, scelta in (
            ('Galassia / equilibrato', dict(format='JPEG'), []),
            ('Campo automatico · IC2177', dict(format='TIFF', bits=16, linear=True,
                                              field_target='IC2177'), ['Auto · stack lineare']),
        ):
            for modulo in old._IOS_MODULES:
                if modulo == 'Fondo mosaico' and not scelta:
                    continue
                with self.subTest(profilo=nome, modulo=modulo):
                    self.confronta(info, scelta + [nome, 'Modulo singolo', modulo])

    def test_valore_fuori_scala_e_virgola_decimale(self):
        info = dict(format='TIFF', bits=16, linear=True, field_target='M31')
        eventi, _, esito = self.confronta(
            info, ['Auto · stack lineare', 'Campo automatico · M31', 'Personalizza'],
            [{'sky_transition': '101'}, {'sky_transition': 'nan'},
             {'sky_transition': '72,5', 'png16': False, 'compare': True}])
        self.assertEqual(sum(e[0] == 'avviso' for e in eventi), 2)
        self.assertEqual(esito[3]['sky_transition'], .725)
        self.assertFalse(esito[4]['png16'])
        self.assertTrue(esito[4]['compare'])

    def test_annullamento(self):
        for scelte, modifiche in (([None], []), (['Delicato', None], []),
                                   (['Delicato', 'Modulo singolo', None], []),
                                   (['Delicato', 'Personalizza'], [None])):
            with self.subTest(scelte=scelte):
                self.assertEqual(self.confronta({'format': 'JPEG'}, scelte, modifiche)[2],
                                 'annullato')

    def test_dialogo_in_animazione(self):
        for testo, tentativi in [('Animation in progress', 8), ('Parametro errato', 1)]:
            for app in (old, ui):
                with self.subTest(app=app.__name__, testo=testo):
                    chiamate = []

                    def mostra():
                        chiamate.append(1)
                        raise ValueError(testo)

                    with patch.object(app, '_IOS_SETTLE', 0), \
                            patch.object(app, '_IOS_LAST_CLOSE', [0.]):
                        with self.assertRaisesRegex(ValueError, testo):
                            app._ios_present('Prova', mostra)
                    self.assertEqual(len(chiamate), tentativi)


class Presentazione(unittest.TestCase):
    def stessa_immagine(self, prima, dopo):
        self.assertEqual(prima.mode, dopo.mode)
        self.assertEqual(prima.size, dopo.size)
        np.testing.assert_array_equal(np.asarray(prima), np.asarray(dopo))

    def test_confronto_prima_dopo(self):
        for formato, forma, rapporto in (
            ('JPEG', (275, 717, 3), {}),
            ('TIFF', (649, 184, 3), dict(linear_mosaic=True, tiff_sky_level_adu=153.)),
            ('FITS', (82, 127, 3), dict(display_parameters=(.004, .03, 140., 4.))),
        ):
            with self.subTest(formato=formato):
                dati = np.random.RandomState(304).uniform(0, 1, forma).astype(np.float32)
                finale = Image.fromarray(np.uint8(255 * (1 - dati)))
                info = dict(format=formato, linear=formato != 'JPEG')
                if info['linear']:
                    dati *= .015
                    dati[28:31, 35:38] = .94
                atteso = old.comparison_image(dati.copy(), info.copy(), finale.copy(), rapporto.copy())
                risultato = presentation.comparison_image(dati, info, finale, rapporto)
                self.stessa_immagine(atteso, risultato)

    def test_errori_confronto(self):
        dati = np.zeros((64, 64, 3), np.float32)
        for info in ({'linear': True}, {'linear': False}):
            with self.subTest(info=info):
                with self.assertRaises(ValueError) as prima:
                    old.comparison_image(dati, info, Image.new('RGB', (32, 32)), {})
                with self.assertRaises(ValueError) as dopo:
                    presentation.comparison_image(dati, info, Image.new('RGB', (32, 32)), {})
                self.assertEqual(prima.exception.args, dopo.exception.args)

    def test_mappa_e_numero_etichette(self):
        oggetti = [dict(name='M31', type='ngc', x=135.2, y=80),
                   dict(name='M32', type='ngc', x=135, y=85),
                   dict(name='α Étoile', type='star', x=270, y=13)]
        for stato, punti in (('local', oggetti), ('available', oggetti),
                             ('available', []), ('unavailable', [])):
            with self.subTest(stato=stato, nomi=len(punti)):
                foto = Image.new('RGB', (274, 128), '#081428')
                meta = dict(ra_deg=10.6, dec_deg=41.2, arcsec_per_pixel=3.,
                            catalogue_status=stato, objects=punti, matches=81, rms_px=.52, job_id=11)
                prima, dopo = deepcopy(meta), deepcopy(meta)
                atteso = old._nova_draw_map(foto.copy(), prima)
                ottenuto = presentation._nova_draw_map(foto, dopo)
                self.stessa_immagine(atteso, ottenuto)
                self.assertEqual(prima, dopo)
                self.assertEqual(bool(dopo['labels_drawn']), bool(punti))


    def test_astrometria_remota_simulata(self):
        # Le sole richieste consentite arrivano alla funzione locale sotto.
        foto = Image.new('RGB', (400, 120), '#102040')
        sorgenti = [(-1, 0), (0, 120)] + [(x + .25, 30.5) for x in range(380)]

        def esegui(app, catalogo):
            richieste, messaggi = [], []
            risposte = {
                'login': {'session': 'sessione-simulata'},
                'url_upload': {'subid': 42},
                'submissions/42': {'job_calibrations': [[77, 12]]},
                'jobs/77/calibration/': {'ra': 10.6, 'dec': 41.2, 'pixscale': 3.},
                'jobs/77/annotations/': catalogo,
            }

            def locale(request, timeout):
                self.assertGreater(timeout, 0)
                url = request.full_url
                base = 'https://nova.astrometry.net/api/'
                self.assertTrue(url.startswith(base))
                dati = None
                if request.data:
                    dati = json.loads(parse_qs(request.data.decode('ascii'))['request-json'][0])
                richieste.append((url, dati))
                return io.BytesIO(json.dumps(risposte[url[len(base):]]).encode())

            with patch('urllib.request.urlopen', side_effect=locale):
                mappa, meta = app.annotate_online(foto.copy(), sorgenti, ' prova ', messaggi.append)
            return mappa, meta, richieste, messaggi

        for catalogo in ({'annotations': [dict(names=['NGC 224', 'M31'], pixelx=41,
                                               pixely=76, type='ngc')]}, {'error': 'Riprova'}):
            with self.subTest(catalogo=catalogo):
                prima = esegui(old, catalogo)
                dopo = esegui(new, catalogo)
                self.stessa_immagine(prima[0], dopo[0])
                self.assertEqual(prima[1:], dopo[1:])
                richiesta = dopo[2][1][1]
                self.assertEqual(len(richiesta['x']), 350)
                self.assertEqual((richiesta['x'][0], richiesta['y'][0]), (1.25, 89.5))
                self.assertEqual(richiesta['publicly_visible'], 'n')
                if 'error' in catalogo:
                    self.assertEqual(dopo[1]['catalogue_status'], 'unavailable')
                else:
                    oggetto = dopo[1]['objects'][0]
                    self.assertEqual((oggetto['name'], oggetto['x'], oggetto['y']), ('M31', 40, 44))

    def test_astrometria_parametri_insufficienti(self):
        foto = Image.new('RGB', (48, 48))
        with patch('urllib.request.urlopen', side_effect=AssertionError('Rete non prevista')):
            for numero, chiave in ((11, 'prova'), (12, '  ')):
                stelle = [(x, 15) for x in range(numero)]
                with self.assertRaises(ValueError) as prima:
                    old.annotate_online(foto, stelle, chiave)
                with self.assertRaises(ValueError) as dopo:
                    new.annotate_online(foto, stelle, chiave)
                self.assertEqual(prima.exception.args, dopo.exception.args)


if __name__ == '__main__':
    unittest.main()
