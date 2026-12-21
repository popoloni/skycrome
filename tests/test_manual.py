"""Percorso manuale reale con i soli controlli nativi simulati."""
from contextlib import contextmanager, redirect_stdout
import io
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cielo.ui import pythonista as ui
from cielo.journal import _Journal
from tests.test_processing import _scene
import Skycrome_v2_5_0 as bundle


OFF = 'No · Bilancia i colori sulle stelle'
ON = 'Sì · Bilancia i colori sulle stelle'


class Manual(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.info = dict(format='JPEG', linear=False)
        self.opts = ui.profiles_for(self.info)['Nebulosa intensa']
        self.out = dict(layers=False, solve=False, compare=False, master=False, png16=False)
        self.journal = _Journal(self.root)
        self.journal.write('INIZIO', 'prova')

    @contextmanager
    def drive(self, answers, exact=(), app=ui):
        self.forms = []
        self.alerts = []
        self.exact = list(exact)
        steps = list(answers)
        def select(title, items):
            self.assertTrue(steps, (title, items))
            self.assertTrue(all(isinstance(x, str) for x in items))
            self.assertEqual(len(items), len(set(items)))
            step = steps.pop(0)
            if step is not None:
                self.assertIn(step, items)
            self.forms.append((title, items))
            return step
        def number(*args):
            value = self.exact.pop(0)
            if isinstance(value, BaseException):
                raise value
            return value
        def obsolete(*args, **kwargs):
            self.fail('La vecchia scheda non deve essere aperta')
        native = dict(dialogs=SimpleNamespace(list_dialog=select, form_dialog=obsolete),
                      console=SimpleNamespace(input_alert=number,
                          alert=lambda *a, **k:self.alerts.append(a)))
        with patch.dict(sys.modules,native), patch.object(app, '_IOS_SETTLE', 0), \
                patch.object(app,'_JOURNAL',[self.journal]), redirect_stdout(io.StringIO()):
            yield
        self.assertFalse(steps)
        self.assertFalse(self.exact)

    def test_exact_switch_and_render_once_in_bundle(self):
        steps = ['Nebulosa intensa', 'Personalizza', OFF, 'Applica','Conserva solo in Pythonista']
        with self.drive(steps, app=bundle), patch.object(bundle, 'process_frame',
                wraps=bundle.process_frame) as render:
            _, _, module, options, outputs = bundle._ios_initial_settings(self.info)
            render.assert_not_called()
            self.assertEqual(options, dict(self.opts, stellar_balance=True))
            self.assertEqual(self.forms[3][1][2], ON)
            result = bundle._ios_review(_scene(), self.info, self.root, module, options, outputs)
            self.assertTrue(result[0][-1]['stellar_balance_applied'])
            render.assert_called_once()
        log = self.journal.read_text()
        steps = ['DIALOGO | Regolazioni', 'CHIUSO | Regolazioni', 'SELEZIONE | stellar_balance',
                 'PARAMETRO | stellar_balance=True','APPLICA | Regolazioni',
                 'CONFERMATE | Regolazioni · stellar_balance=True','ELABORAZIONE | ',
                 'DETTAGLIO | Bilanciamento stellare · misura',
                 'DETTAGLIO | Bilanciamento stellare · applicato', 'COMPLETATA | ']
        offsets = [log.index(s) for s in steps]
        self.assertEqual(offsets, sorted(offsets))

    def test_review_rerender_from_original_noop_and_undo(self):
        answers = ['Regola e riprova',OFF,ON,'Applica','Regola e riprova',OFF,'Applica',
                   'Regola e riprova', ON, 'Annulla', 'Conserva solo in Pythonista']
        image = _scene()
        with self.drive(answers), patch.object(ui,'process_frame',wraps=ui.process_frame) as render:
            result = ui._ios_review(image, self.info, self.root, None, self.opts, self.out)
        self.assertTrue(result[1]['stellar_balance'])
        self.assertFalse(self.opts['stellar_balance'])
        self.assertEqual(render.call_count, 2)
        for args, kwargs in render.call_args_list:
            self.assertIs(args[0], image)

    def test_cancel_draft_is_atomic(self):
        orig = self.opts.copy()
        for choice in (None, 'Annulla'):
            with self.drive([OFF,'No · Salva anche i due livelli',choice]):
                self.assertIsNone(ui._ios_form(self.opts, self.out, False))
        self.assertEqual(orig,self.opts)
        self.assertFalse(any(self.out.values()))

    def test_precise_entry_and_recovery(self):
        steps = [OFF,'67% · Contrasto locale','Inserisci valore…','Applica']
        with self.drive(steps, ['nan','-1','1e309','101','privato','','60,75']):
            options, _ = ui._ios_form(self.opts,self.out,False)
        self.assertEqual(options,dict(self.opts,contrast=.6075,stellar_balance=True))
        self.assertEqual(len(self.alerts),6)
        self.assertNotIn('privato', self.journal.read_text())

    def test_keyboard_cancel_only_affects_current_value(self):
        for value in (KeyboardInterrupt(), None):
            with self.drive([OFF,'67% · Contrasto locale','Inserisci valore…','Applica'], [value]):
                options, _ = ui._ios_form(self.opts,self.out,False)
            self.assertEqual(options,dict(self.opts,stellar_balance=True))

    def test_keyboard_free_steps_and_products(self):
        with self.drive(['67% · Contrasto locale','-1   →   66%','66% · Contrasto locale',
                         '0%', '0% · Contrasto locale', '100%', 'Applica']):
            options, _ = ui._ios_form(self.opts,self.out,False)
        self.assertEqual(options['contrast'],1.)
        with self.drive(['No · Salva PNG sviluppato a 16 bit','Applica']):
            options, out = ui._ios_form(self.opts,self.out,False,products_only=True,high_depth=True)
        self.assertEqual(out,dict(self.out,png16=True))
        self.assertEqual(options,self.opts)
        self.assertNotIn(OFF,self.forms[0][1])

    def test_module_and_mosaic_exclusions(self):
        with self.drive(['Applica']):
            ui._ios_form(self.opts,self.out,False,module='Colore')
        self.assertNotIn(OFF,self.forms[0][1])
        mosaic = ui.profiles_for(dict(linear=True,format='TIFF',bits=16))['Mosaico lineare / cielo urbano']
        with self.drive(['Guida','Applica']):
            ui._ios_form(mosaic,self.out,True,high_depth=True,allow_master=False)
        self.assertNotIn(OFF,self.forms[0][1])
        self.assertEqual(len(self.alerts),2)

    def test_repeated_toggles_no_recursion(self):
        with self.drive([OFF,ON]*16+['Applica']):
            opts, outputs = ui._ios_form(self.opts, self.out, False)
        self.assertEqual(opts, self.opts)
        self.assertEqual(outputs, self.out)
