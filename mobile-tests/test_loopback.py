"""Sessione HTTP completa, dalla sorgente al PNG salvato, senza browser.

SKYCROME_LOOPBACK_IMAGE permette di provare un campo personale senza distribuirlo.
"""
from http.client import HTTPConnection
from io import BytesIO
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from urllib.parse import urlencode

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'mobile-app'), str(ROOT)]
from skymobile.host import make_server
from skymobile.session import Session, DEMO
import Skycrome_v2_5_0 as classic

ADJUST = dict(stellar_balance=True, noise_amount=.81, star_reduction=.68,
              advanced=dict(preserve_faint=55,preserve_texture=25,sky_denoise=40,
                            star_size=92,ring_guard=22,star_color=105),
              finish=dict(gamma=1.05,contrast=6,red=[32,65,132,195]))
LAYERS = {'final':'finale','diffuse':'senza_stelle','stars':'stelle_ridotte'}


class TestLoopback(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.archive = self.root/'archive'
        self.session = Session(root=self.archive)
        self.addCleanup(self.session.close)
        self.server = make_server(self.session)
        worker = threading.Thread(target=self.server.serve_forever,args=(.05,),daemon=True)
        worker.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(worker.join)
        self.addCleanup(self.server.shutdown)

    def request(self, route, payload=None):
        headers = {}
        if isinstance(payload,dict):
            headers['Content-Type'] = 'application/json'
            payload = json.dumps(payload).encode('utf-8')
        elif isinstance(payload,Path):
            headers['Content-Type'] = 'application/octet-stream'
            headers['Content-Length'] = str(payload.stat().st_size)
            payload = payload.open('rb')
        conn = HTTPConnection(*self.server.server_address,timeout=20)
        try:
            conn.request('GET' if payload is None else 'POST',
                         self.server.base+route,payload,headers)
            reply = conn.getresponse()
            body = reply.read()
            self.assertEqual(reply.status,200,body[:200])
            return json.loads(body) if route.startswith('api/') else body
        finally:
            conn.close()
            if hasattr(payload,'close'):
                payload.close()

    def complete(self, action, data):
        seq = self.request('api/'+action,data)['seq']
        deadline = time.monotonic()+180
        while time.monotonic() < deadline:
            state = self.request('api/state')
            self.assertEqual(state['seq'],seq)
            self.assertFalse(state['error'],state['error'])
            if not state['busy']:
                return state
            time.sleep(.08)
        self.fail('Tempo scaduto durante '+action+': '+state['message'])

    def reference(self, source, changes):
        staging = self.root/'classic'
        staging.mkdir()
        quiet = lambda msg: None
        rgb, info = classic._ios_read_sized(source,staging,2048)
        info, plate = classic.analyze_frame(rgb,info,quiet)
        profile = info['suggested_profile']
        options = dict(classic.profiles_for(info)[profile], **changes)
        outputs = dict(layers=True,compare=False,png16=False,master=False,solve=False)
        result = classic.render_revision(rgb,info,options,outputs,staging,quiet,plate)
        return profile,dict(zip(LAYERS,result[:3]))

    def compare_saved(self, source, demo=False):
        first = self.request('api/state')
        self.assertEqual(first['engine'],'2.5.0')
        self.assertIsNone(first['frame'])
        if demo:
            state = self.complete('demo',{'side':2048})
        else:
            query = urlencode(dict(name=source.name,side=2048))
            state = self.complete('upload?'+query,source)
        self.assertEqual(state['demo'],demo)
        result = state['result']
        frame = state['frame']
        changes = {} if demo else ADJUST
        if changes:
            recipe = result['recipe']
            recipe['options'].update(changes)
            state = self.complete('render',dict(frame=frame,recipe=recipe))
            result = state['result']
            self.assertFalse(result['cached'])
        saved = self.complete('export',dict(frame=frame,recipe=result['recipe'],
                                            outputs={'layers':True}))['saved']
        self.assertIn(saved['folder'],self.request('api/archive',{})['jobs'])
        profile,expected = self.reference(source,changes)
        self.assertEqual(result['recipe']['profile'],profile)
        for layer,suffix in LAYERS.items():
            product, = [f for f in saved['files'] if f['name'].endswith('_'+suffix+'.png')]
            path = self.archive/saved['folder']/product['name']
            published = self.request('media/'+product['id']+'?download=1')
            self.assertEqual(len(published),product['size'])
            self.assertTrue(published==path.read_bytes())
            visible = self.request('media/'+result['media'][layer])
            for kind,body in (('vista',visible),('archivio',published)):
                with self.subTest(layer=layer,kind=kind):
                    with Image.open(BytesIO(body)) as im:
                        ref = expected[layer]
                        self.assertEqual((im.format,im.size,im.mode),('PNG',ref.size,ref.mode))
                        self.assertTrue(im.tobytes()==ref.tobytes(),'Pixel diversi dalla 2.5.0')
        diag = self.request('api/diagnostics',{})
        for event in ('INIZIO','FASE','VISTA','SALVATA'):
            self.assertIn('| '+event+' |',diag['log'])
        self.assertNotIn('| AVVISO |',diag['log'])
        self.assertEqual(self.request('media/diagnostica.txt').decode(),diag['log'])
        self.session.close()
        self.assertIn('| FINE |',(self.archive/'diagnostica.log').read_text(encoding='utf-8'))
        self.assertFalse(self.session.work.exists())

    def test_demo(self):
        self.compare_saved(DEMO/'NGC2174.png',demo=True)

    def test_small_upload_with_adjustments(self):
        path = self.root/'Campo ridotto.png'
        with Image.open(DEMO/'NGC2174.png') as im:
            im.resize((224,126)).save(path)
        self.compare_saved(path)

    def test_full_upload_with_adjustments(self):
        source = os.environ.get('SKYCROME_LOOPBACK_IMAGE')
        self.compare_saved(Path(source) if source else DEMO/'NGC2174.png')


if __name__ == '__main__':
    unittest.main()
