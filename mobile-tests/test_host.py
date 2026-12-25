"""Loopback reale, sessione simulata. Nessun accesso all'archivio personale."""
import builtins
from contextlib import redirect_stdout
from http.client import HTTPConnection
from io import BytesIO, StringIO
import json
from pathlib import Path
import runpy
import socket
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.parse import urlsplit


APP = Path(__file__).resolve().parents[1] / 'mobile-app'
sys.path.insert(0, str(APP))
try:
    from skymobile import host
finally:
    sys.path.pop(0)


class _Session:
    def __init__(self, root=None, *, browser_only=False):
        self.browser_only = browser_only
        self.root = root
        self.closed = False
        self.uploaded = None
        self.product = root / 'Luce è blu.png'

    def close(self):
        self.closed = True

    def call(self, action, payload):
        if action == 'busy':
            raise RuntimeError('in corso')
        if action == 'bad':
            raise ValueError('parametro')
        return dict(action=action, params=payload)

    def media(self, key):
        return {'result': self.product}[key]

    def upload(self, path, side):
        self.uploaded = path
        if path.name == 'no.fit':
            raise RuntimeError('occupato')
        path.rename(self.root / path.name)
        return {'filename':path.name, 'side':side}


class TestHTTP(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        web = patch.object(host, 'WEB', self.root)
        web.start()
        self.addCleanup(web.stop)
        self.session = _Session(self.root)
        self.server = host.make_server(self.session)
        self.worker = threading.Thread(target=self.server.serve_forever,args=(.02,),daemon=True)
        self.worker.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.worker.join)
        self.addCleanup(self.server.shutdown)

    def request(self, route, data=None, headers=None, raw=False, method=None):
        conn = HTTPConnection(*self.server.server_address, timeout=3)
        method = method or ('POST' if data is not None else 'GET')
        try:
            conn.request(method, route if raw else self.server.base + route, data, headers or {})
            response = conn.getresponse()
            self.assertEqual(response.getheader('Cache-Control'),'no-store')
            self.assertIsNone(response.getheader('Access-Control-Allow-Origin'))
            return response.status, response.read(), response.headers
        finally:
            conn.close()

    def test_static_only_and_private_origin(self):
        (self.root/'index.html').write_bytes(b'<html>')
        (self.root/'secret.py').write_bytes(b'private')
        self.assertEqual(urlsplit(self.server.url).hostname, '127.0.0.1')
        with host.make_server(self.session) as second:
            self.assertNotEqual(second.base,self.server.base)
        self.assertEqual(self.request('')[:2], (200,b'<html>'))
        self.assertEqual(self.request('/',raw=True)[0],404)
        for key in ('secret.py','../index.html','%2e%2e/index.html',
                    'media/..%2fsecret.py','media/%00','api/../state','api/state/'):
            self.assertEqual(self.request(key)[0],404,key)
        for headers in ({'Host':'example.org'},{'Origin':'https://example.org'}):
            self.assertEqual(self.request('api/state',headers=headers)[0],403)
        self.assertEqual(self.request('api/state',headers={'Origin':'http://'+self.server.authority})[0],200)

    def test_json(self):
        opts = {'Content-Type':'application/json; charset=utf-8'}
        self.assertEqual(json.loads(self.request('api/state')[1])['action'],'state')
        status,body,_ = self.request('api/tune',b'{"side":1280}',opts)
        self.assertEqual(status,200)
        self.assertEqual(json.loads(body),dict(action='tune',params=dict(side=1280)))
        self.assertEqual(self.request('api/tune',b'{}')[0],415)
        for data in (b'invalid',b'[]',b'{"x":1,"x":2}',b'{"x":NaN}',b'{"x":1e400}',b'\xff'):
            self.assertEqual(self.request('api/tune',data,opts)[0],400)
        for route,status,message in [('bad',400,'parametro'),('busy',409,'in corso')]:
            code,body,_ = self.request('api/'+route,b'{}',opts)
            self.assertEqual(code,status)
            self.assertEqual(json.loads(body)['error'],message)

    def test_media_and_download(self):
        data = bytes(range(255))*2000
        self.session.product.write_bytes(data)
        code,body,headers = self.request('media/result?download=1')
        self.assertEqual((code,body),(200,data))
        self.assertEqual(headers.get_content_type(),'image/png')
        self.assertIn('Luce%20%C3%A8%20blu.png',headers.get('Content-Disposition'))
        code,body,headers = self.request('media/result',method='HEAD')
        self.assertEqual((code,body),(200,b''))
        self.assertIsNone(headers.get('Content-Disposition'))
        self.assertEqual(int(headers.get('Content-Length')),len(data))
        self.assertEqual(self.request('media/missing')[0],404)

    def test_sandboxed_file_types(self):
        self.assertTrue(host.FORMATS <= host.MIME.keys())
        self.assertTrue(all(Path(name).suffix in host.MIME for name in host.STATIC))
        with patch('mimetypes.guess_type', side_effect=PermissionError('/etc/apache2/mime.types')) as guess:
            (self.root/'demo.jpg').write_bytes(b'demo')
            self.assertEqual(self.request('demo.jpg')[2].get_content_type(), 'image/jpeg')
            for ext, mime in [('PNG','image/png'), ('tiff','image/tiff'), ('fits','application/fits'),
                              ('json','application/json'), ('txt','text/plain'), ('bin','application/octet-stream')]:
                self.session.product = self.root / ('product.' + ext)
                self.session.product.write_bytes(b'payload')
                code, body, headers = self.request('media/result?download=1')
                self.assertEqual((code, body, headers.get_content_type()), (200, b'payload', mime))
            guess.assert_not_called()

    def test_upload_and_cleanup(self):
        data = b'xyz'*(host.CHUNK+1)
        code,body,_ = self.request('api/upload?name=M%2033.TIFF&side=1280',data)
        self.assertEqual(code,200)
        self.assertEqual(json.loads(body),dict(filename='M 33.TIFF',side=1280))
        self.assertEqual((self.root/'M 33.TIFF').read_bytes(),data)
        self.assertFalse(self.session.uploaded.parent.exists())
        self.assertEqual(self.request('api/upload?name=no.fit',b'xx')[0],409)
        self.assertFalse(self.session.uploaded.parent.exists())
        for query,expected in [('name=x.exe',415),('name=..%2Fout.tif',400),('name=x.fit&side=2560',400),
                               ('name=x.png&name=x.fit',400),('name=%5Cfoo.jpg',400)]:
            self.assertEqual(self.request('api/upload?'+query,b'x')[0],expected)
        headers = {'Content-Length':str(host.MAX_UPLOAD+1)}
        self.assertEqual(self.request('api/upload?name=x.fit',b'',headers)[0],413)

    def test_upload_never_requests_a_whole_file(self):
        class Stream(BytesIO):
            def read(self, n=-1):
                if not 0 < n <= host.CHUNK:
                    raise AssertionError('lettura non limitata')
                return super().read(n)
        request = object.__new__(host._Handler)
        request.server = self.server
        request.headers = host._Handler.MessageClass()
        size = 5*host.CHUNK+1
        request.headers['Content-Length'] = str(size)
        request.rfile = Stream(bytes(size))
        request._upload('name=test.fits')
        self.assertEqual((self.root/'test.fits').stat().st_size,size)
        request.rfile = Stream(b'truncated')
        with self.assertRaisesRegex(ValueError,'interrotto'):
            request._upload('name=bad.fits')
        self.assertFalse((self.root/'bad.fits').exists())

    def test_idle_socket_does_not_block_exit(self):
        with socket.create_connection(self.server.server_address,timeout=2) as idle:
            idle.sendall(b'GET /')
            self.assertEqual(self.request('api/state')[0],200)
            self.server.shutdown()
            self.server.server_close()
            self.assertEqual(idle.recv(1),b'')


class TestLauncher(unittest.TestCase):
    def test_mac_detection(self):
        for attrs, expected in [
                ({'isiOSAppOnMac':lambda: True}, True),
                ({'isMacCatalystApp':lambda: True}, True),
                ({'isiOSAppOnMac':lambda: False, 'isMacCatalystApp':lambda: False}, False),
                ({}, False)]:
            process = SimpleNamespace(**attrs)
            objc = SimpleNamespace(ObjCClass=lambda name:SimpleNamespace(processInfo=lambda:process))
            with patch.dict(sys.modules, {'objc_util':objc}):
                self.assertEqual(host._pythonista_on_mac(), expected)

    def test_mac_shortcut_and_forced_launch(self):
        # Exercise the actual HTTP server even when macOS refuses to open Safari.
        from skymobile import native
        original_join = threading.Thread.join
        for detected, extra in [(True, []), (False, ['--mac']), (True, ['--no-browser'])]:
            output, browser = StringIO(), Mock()
            if not detected:
                browser.get.side_effect = RuntimeError('No external browser')
            responses = []
            def stop(thread, timeout=None):
                if timeout != .5:
                    return original_join(thread, timeout)
                target = urlsplit(output.getvalue().splitlines()[-1])
                conn = HTTPConnection(target.netloc, timeout=3)
                try:
                    conn.request('GET', target.path+'api/state')
                    responses.append(json.loads(conn.getresponse().read())['native'])
                    conn.request('POST', target.path+'api/pick', b'{"source":"file"}',
                                 {'Content-Type':'application/json'})
                    responses.append(conn.getresponse().status)
                finally:
                    conn.close()
                raise KeyboardInterrupt

            with tempfile.TemporaryDirectory() as root, redirect_stdout(output), \
                    patch.object(host, '_pythonista_on_mac', return_value=detected), \
                    patch.dict(sys.modules, {'webbrowser':browser}), \
                    patch.object(native, 'available', return_value=True) as panels, \
                    patch.object(threading.Thread, 'join', stop), patch.object(host, '_show') as show:
                host.run(['--root',root] + extra)
                show.assert_not_called()
                panels.assert_not_called()
                self.assertEqual(responses, [False, 400])
                if '--no-browser' in extra:
                    browser.get.assert_not_called()
                    self.assertEqual(len(output.getvalue().splitlines()), 1)
                else:
                    browser.get.assert_called_once_with('safari')
                    if detected:
                        browser.get.return_value.open.assert_called_once_with(output.getvalue().splitlines()[-1])

    def test_language_is_applied_before_help_and_is_temporary(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from cielo.i18n import get_language
        previous = get_language()
        for code, text in [('en', 'Show this help and exit'), ('it', 'Mostra la guida ed esci')]:
            output = StringIO()
            with redirect_stdout(output), self.assertRaises(SystemExit) as result:
                host.run(['--help', '--lang', code])
            self.assertEqual(result.exception.code, 0)
            self.assertIn(text, output.getvalue())
            self.assertEqual(previous, get_language())

    def test_headless_url_and_shutdown(self):
        sessions = []
        class Capture(_Session):
            def __init__(self, **kw):
                super().__init__(**kw)
                sessions.append(self)

        class CheckURL(StringIO):
            def write(self, s):
                if s.startswith('http://'):
                    target = urlsplit(s)
                    conn = HTTPConnection(target.netloc,timeout=2)
                    try:
                        conn.request('GET', target.path+'api/state')
                        self.status = conn.getresponse().status
                    finally:
                        conn.close()
                return super().write(s)

        output = CheckURL()
        # Interrupt only the foreground wait. Server cleanup still performs
        # its normal shutdown and final unbounded join.
        original_join = threading.Thread.join
        def stop(thread, timeout=None):
            if timeout == .5:
                raise KeyboardInterrupt
            return original_join(thread,timeout)

        with tempfile.TemporaryDirectory() as root, redirect_stdout(output), \
                patch.dict(sys.modules,{'skymobile.session':SimpleNamespace(Session=Capture)}), \
                patch.object(threading.Thread,'join',stop), patch.object(host,'_show') as browser:
            host.run(['--root',root,'--no-browser'])
            self.assertEqual(sessions[0].root,Path(root).resolve())
            browser.assert_not_called()
        self.assertEqual(output.status,200)
        self.assertTrue(sessions[0].closed)

    def test_juno_or_desktop(self):
        server = SimpleNamespace(url='http://127.0.0.1:1234/test/')
        browser = Mock()
        with patch.dict(sys.modules, {'ui':None, 'webbrowser':browser}):
            sys.modules.pop('juno',None)
            with patch.object(sys,'platform','linux'):
                self.assertFalse(host._show(server))
                browser.open_new.assert_called_once_with(server.url)
                browser.open.assert_not_called()
                sys.modules['juno'] = object()
                self.assertFalse(host._show(server))
                browser.open.assert_called_once_with(server.url)
                browser.open_new.assert_called_once_with(server.url)

    def test_two_pythonista_runs_restore_host(self):
        original_import = builtins.__import__
        launcher = runpy.run_path(str(APP / 'main.py'))
        seen,urls,sessions,events = [],[],[],[]
        class Session(_Session):
            def __init__(self, **kw):
                super().__init__(**kw)
                sessions.append(self)
        def local_import(name,*args,**kwargs):
            if name == 'skymobile.session':
                seen.append(sys.modules['skymobile.host'])
                return SimpleNamespace(Session=Session)
            return original_import(name,*args,**kwargs)

        class View:
            def load_url(self, url):
                urls.append(url)
            def present(self, mode, **kwargs):
                events.append(mode)
            def wait_modal(self):
                events.append('wait')
                target = urlsplit(urls[-1])
                conn = HTTPConnection(target.netloc,timeout=2)
                try:
                    conn.request('GET', target.path+'api/state')
                    events.append(conn.getresponse().status)
                finally:
                    conn.close()

        output = StringIO()
        previous = sys.path[:]
        with tempfile.TemporaryDirectory() as root, redirect_stdout(output), \
                patch.dict(sys.modules,{'ui':SimpleNamespace(WebView=View)}), \
                patch.object(builtins,'__import__',local_import):
            for _ in range(2):
                launcher['run'](['--root',root,'--port','0'])
                self.assertIs(sys.modules['skymobile.host'],host)
                self.assertEqual(previous,sys.path)
                self.assertTrue(sessions[-1].closed)
                self.assertFalse(sessions[-1].browser_only)
        self.assertIsNot(seen[0],seen[1])
        self.assertEqual(events,['fullscreen','wait',200]*2)
        self.assertNotEqual(urls[0],urls[1])
        self.assertEqual(urls,output.getvalue().splitlines())


if __name__ == '__main__':
    unittest.main()
