"""Sessione mobile locale. Worker reale, immagini piccole, nessun servizio esterno."""
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'mobile-app'), str(ROOT)]
from skymobile import session


class SessionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base/'Skycrome'
        self.s = session.Session(self.root)
        self.addCleanup(self.s.close)
        self.calls = []
        self.gate = None

        def render(frame, recipe, outputs, staging, progress):
            # Encode the requested setting in actual pixels. This also detects
            # publishing an older preview with the correct new JSON metadata.
            value = round(100 * recipe['options'].get('noise_amount', 1))
            self.calls.append(value)
            if self.gate:
                entered, release = self.gate
                entered.set()
                if not release.wait(8):
                    raise RuntimeError('Test fermo prima della revisione')
            progress('Controllo revisione')
            final = Image.new('RGB', (64,48), (value,5,0))
            diffuse = Image.new('RGB', (64,48), (value,0,0))
            stars = Image.new('RGB', (64,48), (0,5,0))
            return final, diffuse, stars, [], {'test':value}

        fake = patch.object(session.Frame, 'render', render)
        fake.start()
        self.addCleanup(fake.stop)

    def state(self):
        return self.s.call('state', {})

    def wait(self, error=False):
        # The worker marks the view as ready just before releasing temporary
        # input paths. Wait for both milestones before inspecting the folder.
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            with self.s.cv:
                state = self.state()
                if not state['busy'] and self.s.running is None:
                    self.assertEqual(bool(state['error']), error, state['error'])
                    return state
            time.sleep(.005)
        self.fail('Worker bloccato in ' + self.state()['message'])

    def image(self, name):
        path = self.base / (name + '.png')
        Image.new('RGB', (64,48), (13,24,29)).save(path)
        return path

    def load(self, name='Prima'):
        self.s.upload(self.image(name), 2048)
        return self.wait()

    def request(self, value=35, **values):
        return dict(frame=self.state()['frame'],
                    recipe=dict(profile='Delicato', linear=None, mosaic=None, module=None,
                                options={'noise_amount':value/100}), **values)

    @contextmanager
    def pause_render(self):
        entered, release = threading.Event(), threading.Event()
        self.gate = entered, release
        try:
            self.s.call('render', self.request(11))
            self.assertTrue(entered.wait(5), 'La prima revisione non è partita')
            yield
        finally:
            self.gate = None
            release.set()

    def red(self, key):
        with Image.open(self.s.media(key)) as im:
            return im.getpixel((0,0))[0]

    def test_ui_events_are_bounded_and_do_not_change_worker_state(self):
        state = self.load()
        for event in ('ready','idle-commit','unchanged','timeout','preview-off','error'):
            self.assertEqual(self.s.call('ui', dict(seq=1, event=event)), {'ok': True})
            self.assertIn(f' | UI | Revisione 1 · {event} | ', self.s.log.read_text())
        self.assertEqual(self.state(), state)
        self.assertIsNone(self.s.log.interrupted())
        before = self.s.log.read_text()
        for invalid in ({}, {'event':'ready'}, {'seq':1}, dict(event=[],seq=1),
                        dict(event='private',seq=1), dict(event='ready',seq=1,url='private'),
                        *(dict(event='ready',seq=n) for n in (False, 1.0, -1, 2**31, 'private'))):
            with self.assertRaises(ValueError):
                self.s.call('ui', invalid)
        self.assertEqual(self.s.log.read_text(), before)
        self.s.log.write('FASE', 'Worker')
        self.s.call('ui', dict(seq=0, event='timeout'))
        self.assertIn(' | FASE | Worker | ', self.s.log.interrupted())

    def test_render_logs_green_reduction_and_reset(self):
        self.load()
        for value in (100, 0, None):
            payload = self.request()
            if value is not None:
                payload['recipe']['options']['advanced'] = {'suppress_green': value}
            seq = self.s.call('render', payload)['seq']
            self.wait()
            log = self.s.log.read_text()
            received = f' | RENDER | Revisione {seq} · Riduci verde {value or 0}% | '
            self.assertLess(log.index(received), log.index(f' | VISTA | Revisione {seq} · '))

    def test_change_language_during_a_render_keeps_both_revisions(self):
        from contextvars import Context
        self.s.language = 'en'
        first = self.load()['result']
        client = Context()
        with self.pause_render():
            seq = self.state()['seq']
            reply = client.run(self.s.call, 'language', {'code': 'it'})
            self.assertEqual('it', reply['language'])
            self.assertEqual(self.state()['result'], first)
            self.assertEqual('it', self.s.display_language('en'))
        state = self.wait()
        self.assertEqual(self.calls, [100, 11])
        self.assertEqual(seq, state['result']['seq'])
        self.assertEqual(self.red(state['result']['media']['final']), 11)
        self.assertEqual(self.red(first['media']['final']), 100)
        self.assertEqual((self.root / 'language.txt').read_text(), 'it\n')

    def test_reject_invalid_preference_without_mutating_the_session(self):
        self.s.language = 'it'
        for payload in ({}, {'code': '../en'}, {'code': ['it']}, {'code': 'en', 'extra': 1}):
            with self.assertRaises(ValueError):
                self.s.call('language', payload)
        self.assertEqual(self.s.display_language(), 'it')
        self.assertFalse((self.root / 'language.txt').exists())

    def test_latest_revision_wins_and_old_views_are_bounded(self):
        first = self.load()['result']
        old_key = first['media']['final']
        old_path = self.s.media(old_key)
        with self.pause_render():
            for n in (22,33,44):
                seq = self.s.call('render', self.request(n))['seq']
            self.assertEqual(self.state()['result'], first)
            self.assertEqual(self.red(old_key), 100)
        state = self.wait()
        self.assertEqual(self.calls, [100,11,44])
        self.assertEqual((state['completed'],state['discarded']), (2,3))
        self.assertEqual(state['result']['seq'], seq)
        self.assertEqual(self.red(state['result']['media']['final']), 44)
        self.s.call('render', self.request(55))
        self.wait()
        self.assertIsNone(self.s.media(old_key))
        self.assertFalse(old_path.exists())
        self.assertEqual(self.red(state['result']['media']['final']), 44)
        self.assertEqual(len(list(self.s.work.iterdir())), 2)

    def test_cancel_discard_inflight_and_pending_then_resume(self):
        first = self.load()['result']
        with self.pause_render():
            self.s.call('render', self.request(29))
            seq = self.s.call('cancel', {})['seq']
            self.assertFalse(self.state()['busy'])
        state = self.wait()
        self.assertEqual((state['kind'],state['seq'],state['result']), ('cancel',seq,first))
        self.assertEqual(state['discarded'],2)
        self.assertEqual(self.calls, [100,11])
        self.assertEqual(len(list(self.s.work.iterdir())), 1)
        self.s.call('render', self.request(50))
        self.assertEqual(self.red(self.wait()['result']['media']['final']), 50)

    def test_new_photo_supersedes_render_and_invalidates_old_draft(self):
        old = self.load()
        stale = self.request()
        with self.pause_render():
            self.s.upload(self.image('Seconda'), 1280)
            with self.assertRaises(RuntimeError):
                self.s.call('render', stale)
        current = self.wait()
        self.assertNotEqual(current['frame'], old['frame'])
        self.assertEqual(current['frame'], current['result']['frame'])
        self.assertEqual(self.calls, [100,11,100])
        with self.assertRaises(RuntimeError):
            self.s.call('export', stale)
        desc = self.s.call('describe', {'frame':current['frame']})
        self.assertEqual(desc['name'],'Seconda')
        self.assertFalse(list(self.s.work.rglob('Seconda.png')))
        self.assertFalse(list(self.s.work.rglob('Prima.png')))

    def test_cancel_queued_upload_and_cleanup_on_close(self):
        first = self.load()
        before = set(self.s.work.iterdir())
        with self.s.cv:
            self.s.upload(self.image('Interrotta'), 2048)
            self.assertTrue(list(self.s.work.rglob('Interrotta.png')))
            self.s.call('cancel', {})
            self.assertEqual(set(self.s.work.iterdir()), before)
        self.assertEqual(self.wait()['result'],first['result'])
        self.assertEqual(self.state()['discarded'],1)
        self.s.close()
        self.assertFalse(self.s.thread.is_alive())
        self.assertFalse(self.s.work.exists())
        self.assertIsNone(self.s.frame)
        with self.assertRaises(RuntimeError):
            self.s.call('state', {})

    def test_close_joins_worker_before_returning_to_launcher(self):
        self.load()
        closer = threading.Thread(target=self.s.close, daemon=True)
        with patch.object(self.s.thread, 'join', wraps=self.s.thread.join) as joining:
            with self.pause_render():
                self.s.call('render', self.request(81))
                closer.start()
                with self.s.cv:
                    self.assertTrue(self.s.cv.wait_for(lambda:self.s.closed, timeout=3))
                self.assertTrue(closer.is_alive())
                self.assertTrue(self.s.work.exists())
            closer.join(timeout=3)
            self.assertFalse(closer.is_alive())
            joining.assert_called_once_with()
        self.assertFalse(self.s.thread.is_alive())
        self.assertEqual(self.calls,[100,11])
        self.assertFalse(self.s.work.exists())
        self.assertIn(' | FINE | ',self.s.log.read_text().splitlines()[-1])

    def test_cancel_during_read_releases_inputs_without_replacing_frame(self):
        first = self.load()
        before = set(self.s.work.iterdir())
        entered, release = threading.Event(), threading.Event()
        reader = session.Frame.load

        def held_reader(*args):
            entered.set()
            if not release.wait(8):
                raise RuntimeError('Test fermo in lettura')
            return reader(*args)

        with patch.object(session.Frame, 'load', side_effect=held_reader):
            try:
                self.s.upload(self.image('InLettura'), 2048)
                self.assertTrue(entered.wait(5))
                with self.assertRaises(RuntimeError):
                    self.s.upload(self.image('Occupata'), 1280)
                self.s.call('cancel', {})
            finally:
                release.set()
            state = self.wait()
        self.assertEqual(state['result'], first['result'])
        self.assertEqual(set(self.s.work.iterdir()), before)
        self.assertEqual(self.calls, [100])

    def test_demo_cache_is_preview_only(self):
        recipe = self.load()['result']['recipe']
        example = self.image('NGC2174')
        (self.base / 'sample.json').write_text(json.dumps(recipe), encoding='utf-8')
        for key in session.LAYERS:
            Image.new('RGB', (64,48), (42,0,0)).save(self.base/(key + '.png'))
        with patch.object(session, 'DEMO', example.parent):
            self.s.call('demo', {})
            view = self.wait()['result']
            self.assertTrue(view['cached'])
            self.assertEqual(self.red(view['media']['final']),42)
            self.assertEqual(self.calls,[100])
            self.s.call('export',dict(frame=view['frame'],recipe=view['recipe']))
            saved = self.wait()['saved']
            self.assertEqual(self.calls,[100,100])
            self.assertEqual(self.red(saved['files'][0]['id']),100)

    def test_export_uses_requested_recipe_even_while_rendering(self):
        self.load()
        with self.pause_render():
            self.s.call('render',self.request(22))
            self.s.call('export', self.request(73, outputs={'layers':True}))
            with self.assertRaises(RuntimeError):
                self.s.call('render', self.request(35))
        saved = self.wait()['saved']
        self.assertEqual(self.calls,[100,11,73])
        job = self.root / saved['folder']
        report = json.loads((job / 'elaborazione.json').read_text(encoding='utf-8'))
        self.assertEqual(report['opzioni']['noise_amount'], .73)
        self.assertEqual(report['risultati']['test'], 73)
        self.assertTrue(saved['files'][0]['name'].endswith('_finale.png'))
        self.assertEqual(self.red(saved['files'][0]['id']), 73)
        self.assertEqual(len(list(job.glob('*.png'))),3)

    def test_archive_reopen_and_lossless_reuse(self):
        initial = self.load()['result']
        self.s.call('export',dict(frame=initial['frame'],recipe=initial['recipe']))
        saved = self.wait()['saved']
        self.assertEqual(self.calls,[100])
        job = self.root / saved['folder']
        (self.root / '.nascosta').mkdir()
        (self.root / '.nascosta' / 'test_finale.png').touch()
        (self.root / 'alias').symlink_to(job, target_is_directory=True)
        (job / 'altro.png').symlink_to(self.image('esterno'))
        (job / 'scarta.txt').touch()
        (job / '.temp.json').touch()
        self.s.close()
        self.s = session.Session(self.root)
        self.addCleanup(self.s.close)
        self.assertFalse(self.state()['notice'])
        self.assertEqual(self.s.call('archive', {})['jobs'],[job.name])
        with self.assertRaises(ValueError):
            self.s.call('products', {'folder':'../' + job.name})
        items = self.s.call('products', {'folder':job.name})['files']
        self.assertEqual([x['name'] for x in items],[x['name'] for x in saved['files']])
        self.assertEqual(self.red(items[0]['id']),100)
        self.assertIsNone(self.s.media('../esterno.png'))

    def test_failed_upload_and_failed_render_keep_last_good_view(self):
        good = self.load()
        path = self.base / 'illeggibile.png'
        path.write_bytes(b'Not a PNG')
        with self.assertRaises(ValueError):
            self.s.upload(path, 42)
        self.assertTrue(path.is_file())
        self.s.upload(path, 2048)
        state = self.wait(error=True)
        self.assertEqual(state['result'],good['result'])
        self.assertFalse(list(self.s.work.rglob(path.name)))
        with patch.object(session.Frame, 'render', side_effect=MemoryError):
            self.s.call('render',self.request(87))
            state = self.wait(error=True)
        self.assertIn('1280',state['error'])
        self.assertEqual(state['result'],good['result'])
        self.assertEqual(self.red(state['result']['media']['final']),100)
        self.assertNotEqual(self.load('Riprova')['frame'],good['frame'])

    def test_native_cancel_and_share_use_saved_pngs_only(self):
        first = self.load()
        with patch.object(session.native,'available',return_value=True), \
             patch.object(session.native,'load',side_effect=session.native.Cancelled), \
             patch.object(session.native,'share') as send:
            self.s.call('pick',dict(source='photo'))
            self.assertEqual(self.wait()['result'],first['result'])
            self.s.call('export',self.request(73))
            items = self.wait()['saved']['files']
            with self.assertRaises(ValueError):
                self.s.call('share', dict(destination='photo',ids=['../src']))
            with self.pause_render():
                self.s.call('share',dict(destination='photo',ids=[f['id'] for f in items]))
                with self.assertRaises(RuntimeError):
                    self.s.call('render',self.request())
            self.wait()
            send.assert_called_once_with([self.s.media(items[0]['id'])],'photo')

    def test_only_diagnostics_can_leave_scratch_and_only_via_files(self):
        preview = self.load()['result']['media']['final']
        self.s.call('export',self.request())
        saved = self.wait()['saved']['files'][0]['id']
        request = dict(destination='file',ids=['diagnostica.txt'])
        with patch.object(session.native,'available',return_value=True), \
             patch.object(session.native,'share') as send:
            with self.assertRaises(ValueError):
                self.s.call('share',request)
            log = self.s.call('diagnostics',{})['log']
            path = self.s.media('diagnostica.txt')
            self.assertEqual(path.read_text(encoding='utf-8'),log)
            for bad in (dict(ids=[preview]),dict(ids=[path.name]),
                        dict(ids=['diagnostica.txt',saved]),dict(destination='photo'),
                        dict(destination='share')):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    self.s.call('share',dict(request,**bad))
            send.assert_not_called()
            self.s.call('share',request)
            self.wait()
            send.assert_called_once_with([path],'file')
        with patch.object(session.native,'available',return_value=False):
            with self.assertRaises(ValueError):
                self.s.call('share',request)

    def test_online_export_supersedes_preview_with_explicit_consent(self):
        self.load()
        output = Image.new('RGB',(64,48),(10,20,30)), {'status':'ok'}
        with patch.object(session.api,'annotate_online',return_value=output) as send:
            with self.pause_render():
                self.s.call('online',self.request(77,confirm=True,key='chiave-test'))
                with self.assertRaises(RuntimeError):
                    self.s.call('render',self.request())
                send.assert_not_called()
            saved = self.wait()['saved']
            send.assert_called_once()
            self.assertEqual(send.call_args.args[2],'chiave-test')
        self.assertEqual(self.calls,[100,11,77])
        self.assertEqual(self.red(saved['files'][0]['id']),77)
        self.assertTrue(any(f['name'].endswith('_mappa_online.png') for f in saved['files']))

    def test_preset_operations_require_confirmation(self):
        self.load()
        req = self.request(62,name='Sfumature',scope='DWARF',family='Galassia')
        row, = self.s.call('store',req)['presets']
        self.assertNotIn('options',row)
        other = self.request(14,id=row['id'])
        applied = self.s.call('apply',other)['options']
        self.assertEqual(applied['noise_amount'],.62)
        for action in ('store','delete'):
            with self.assertRaises(ValueError):
                self.s.call(action,dict(req,id=row['id'],confirm=1))
        self.s.call('store',dict(req,id=row['id'],confirm=True,recipe=other['recipe']))
        self.assertEqual(self.s.call('apply',other)['options']['noise_amount'],.14)
        self.assertEqual(self.s.call('delete',dict(other,confirm=True))['presets'],[])
        with self.assertRaises(ValueError):
            self.s.call('apply',other)

    def test_diagnostics_and_online_consent_without_network(self):
        self.load()
        secret = 'chiave-fittizia'
        with patch.object(session.api,'annotate_online',side_effect=OSError(secret)) as send:
            for opts in (dict(key=secret),dict(confirm=True,key=' '),dict(confirm=True,key=None),
                         dict(confirm=True,key=1),dict(confirm=True,key=False)):
                with self.assertRaises(ValueError):
                    self.s.call('online',self.request(**opts))
            send.assert_not_called()
            self.s.call('online',self.request(confirm=True,key=secret))
            state = self.wait(error=True)
            self.assertNotIn(secret, state['error'])
            send.assert_called_once()
        data = self.s.call('diagnostics',{})
        self.assertNotIn(secret,data['log'])
        self.assertIn('AVVISO',data['log'])
        self.assertEqual(data['completed'],1)
        self.assertEqual(self.s.media('diagnostica.txt').read_text(encoding='utf-8'),data['log'])

    def test_interruption_notice_shown_once_and_preserved_in_diagnostics(self):
        self.s.close()
        journal = session._Journal(self.root)
        journal.write('INIZIO','sessione interrotta')
        journal.write('FASE','Regolazioni')
        for interrupted in (True,False):
            current = session.Session(self.root)
            try:
                status = current.call('state',{})
                self.assertEqual(bool(status['notice']),interrupted)
                previous = current.call('diagnostics',{})['last']
                self.assertIn('sessione interrotta',previous)
                self.assertIn('Regolazioni',previous)
            finally:
                current.close()
