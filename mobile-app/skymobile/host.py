"""Interfaccia HTTP privata per una sessione locale di Skycrome."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import re
import secrets
import socket
import stat
import sys
import tempfile
import threading
import traceback
from urllib.parse import parse_qs, quote, unquote, urlsplit

from cielo.i18n import (NESTED_UI_FIELDS, browser_language, language_options,
                        message_patterns, translations, tr, use_language)


WEB = Path(__file__).resolve().parents[1] / 'web'
STATIC = frozenset(('index.html', 'style.css', 'controls.css', 'app.js', 'preview.js',
                    'controls.js', 'icons.svg', 'logo.svg', 'demo.webp', 'demo.jpg'))
FORMATS = frozenset(('.png', '.jpeg', '.jpg', '.webp', '.heic', '.heif',
                     '.tif', '.tiff', '.fit', '.fits', '.fts'))
MAX_UPLOAD = 300 * 1024 * 1024
MAX_JSON = 1024 * 1024
CHUNK = 128 * 1024
# Pythonista on macOS cannot read /etc/apache2/mime.types. Never consult
# the system MIME database, even for an unknown download extension.
MIME = {'.js': 'text/javascript', '.css': 'text/css', '.html': 'text/html',
        '.svg': 'image/svg+xml', '.webp': 'image/webp',
        '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png',
        '.heic': 'image/heic', '.heif': 'image/heif',
        '.tif': 'image/tiff', '.tiff': 'image/tiff',
        '.json': 'application/json', '.txt': 'text/plain', '.zip': 'application/zip',
        '.fit': 'application/fits', '.fits': 'application/fits', '.fts': 'application/fits'}


def locale_script(language):
    """Supply the same validated language list and offline text to every client."""
    languages = language_options()
    payload = dict(language=language, languages=languages, nested=NESTED_UI_FIELDS,
                   messages={code: translations(code) for code, _ in languages},
                   templates={code: [(rx.pattern, keys, target)
                                     for _, rx, keys, target in message_patterns(code)]
                              for code, _ in languages})
    script = (WEB / 'i18n.js').read_bytes().rstrip()
    return script + b'(' + json.dumps(payload, separators=(',', ':')).encode() + b');\n'


class _HTTPProblem(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def _name(value):
    # A display name is retained for the session, never interpreted as a path.
    if (not value or value.startswith('.') or len(value.encode('utf-8')) > 240
            or any(c in '/\\:' or ord(c) < 32 or ord(c) == 127 for c in value)):
        raise ValueError('Nome non valido.')
    return value


def _unique_pairs(pairs):
    values = dict(pairs)
    if len(pairs) != len(values):
        raise ValueError('Campo JSON duplicato.')
    return values


def _invalid_constant(_):
    raise ValueError('Numero JSON non valido.')


def _finite(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError('Numero JSON fuori intervallo.')
    return number


class _Handler(BaseHTTPRequestHandler):
    # Single request per connection. Never interpret an unread body as a request.
    timeout = 30
    server_version = 'Skycrome'
    sys_version = ''

    def log_message(self, *args):
        pass  # The request target contains the private token and possibly a filename.

    def _headers(self, code, size, mime, filename=None):
        self.send_response(code)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(size))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.send_header('Content-Security-Policy',
                         "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "img-src 'self' blob: data:; frame-ancestors 'none'; base-uri 'none'; object-src 'none'")
        if filename is not None:
            fallback = re.sub(r'[^A-Za-z0-9._ -]', '_', filename)
            self.send_header('Content-Disposition',
                             f'attachment; filename="{fallback}"; filename*=UTF-8\'\'{quote(filename, safe="")}')
        self.end_headers()

    def _json(self, data, status=200):
        body = json.dumps(data, allow_nan=False, separators=(',', ':')).encode()
        self._headers(status, len(body), 'application/json; charset=utf-8')
        if self.command != 'HEAD':
            self.wfile.write(body)

    def send_error(self, code, message=None, explain=None):
        self._json({'error': self.responses.get(code, ('Richiesta non valida.',))[0]}, code)

    def _file(self, path, download=False):
        # The session resolves IDs. It returns an immutable product path.
        # Pin the opened inode and its size while streaming, even during a new render.
        if path.is_symlink() or not path.is_file():
            raise FileNotFoundError
        with path.open('rb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode):
                raise FileNotFoundError
            mime = MIME.get(path.suffix.lower(), 'application/octet-stream')
            self._headers(200, info.st_size, mime,
                          path.name if download else None)
            if self.command != 'HEAD':
                remaining = info.st_size
                while remaining:
                    data = stream.read(min(CHUNK, remaining))
                    if not data:
                        break
                    self.wfile.write(data)
                    remaining -= len(data)

    def _length(self, limit):
        lengths = self.headers.get_all('Content-Length', [])
        if (len(lengths) != 1 or not re.fullmatch('[0-9]+', lengths[0])
                or 'Transfer-Encoding' in self.headers):
            raise ValueError('Lunghezza della richiesta non valida.')
        length = int(lengths[0])
        if length > limit:
            raise _HTTPProblem(413, 'File troppo grande. Limite 300 MiB.' if limit == MAX_UPLOAD
                               else 'Richiesta JSON troppo grande.')
        if not length:
            raise ValueError('Richiesta vuota.')
        return length

    def _upload(self, query):
        size = self._length(MAX_UPLOAD)
        if self.headers.get_content_type().startswith('multipart/'):
            raise _HTTPProblem(415, 'Invia i dati del file direttamente.')
        params = parse_qs(query, keep_blank_values=True, max_num_fields=3, errors='strict')
        if any(len(v) != 1 for v in params.values()) or set(params) - {'name','side','ticket'}:
            raise ValueError('Parametri di caricamento non validi.')
        name = _name(params.get('name', [''])[0])
        side = params.get('side', ['2048'])[0]
        if side not in ('1280', '2048'):
            raise ValueError('Scegli un lato di 1280 o 2048 pixel.')
        if Path(name).suffix.lower() not in FORMATS:
            raise _HTTPProblem(415, 'Formato non supportato. Usa JPEG, PNG, WebP, HEIF, TIFF o FITS.')
        with tempfile.TemporaryDirectory(prefix='skycrome-') as folder:
            target = Path(folder) / name
            with target.open('xb') as stream:
                while size:
                    chunk = self.rfile.read(min(CHUNK, size))
                    if not chunk:
                        raise ValueError('Trasferimento interrotto.')
                    stream.write(chunk)
                    size -= len(chunk)
            # Session moves the input before returning, even for asynchronous work.
            if 'ticket' in params:
                return self.server.session.upload(target, int(side), ticket=params['ticket'][0])
            return self.server.session.upload(target, int(side))

    def _route(self):
        if self.headers.get_all('Host') != [self.server.authority]:
            raise _HTTPProblem(403, 'Host non valido.')
        if self.headers.get_all('Origin', []) not in ([], ['http://' + self.server.authority]):
            raise _HTTPProblem(403, 'Origine non valida.')
        if not self.path.startswith(self.server.base):
            raise FileNotFoundError
        parts = urlsplit(self.path)
        route = parts.path[len(self.server.base):]
        if self.command in ('GET','HEAD'):
            if route == 'i18n.js':
                hint = browser_language(self.headers.get('Accept-Language', ''))
                code = self.server.session.display_language(hint)
                script = locale_script(code)
                self._headers(200, len(script), 'text/javascript; charset=utf-8')
                if self.command != 'HEAD':
                    self.wfile.write(script)
                return
            if not route or route in STATIC:
                return self._file(WEB / (route or 'index.html'))
            if route == 'api/state':
                return self._json(self.server.session.call('state', {}))
            if route.startswith('media/'):
                try:
                    key = _name(unquote(route[6:], errors='strict'))
                    path = self.server.session.media(key)
                except (KeyError, ValueError):
                    raise FileNotFoundError from None
                if path is None:
                    raise FileNotFoundError
                download = parse_qs(parts.query, max_num_fields=8).get('download') == ['1']
                return self._file(Path(path), download)
            raise FileNotFoundError
        if route == 'api/upload':
            return self._json(self._upload(parts.query))
        if not re.fullmatch(r'api/[A-Za-z][A-Za-z0-9_-]{0,63}', route):
            raise FileNotFoundError
        if self.headers.get_content_type() != 'application/json':
            raise _HTTPProblem(415, 'È richiesto un oggetto JSON.')
        length = self._length(MAX_JSON)
        data = self.rfile.read(length)
        if len(data) != length:
            raise ValueError('Richiesta incompleta.')
        payload = json.loads(data.decode('utf-8'), object_pairs_hook=_unique_pairs, parse_float=_finite,
                             parse_constant=_invalid_constant)
        if not isinstance(payload, dict):
            raise ValueError('È richiesto un oggetto JSON.')
        self._json(self.server.session.call(route[4:], payload))

    def _process(self):
        try:
            self._route()
        except _HTTPProblem as exc:
            self._json({'error': str(exc)}, exc.status)
        except FileNotFoundError:
            self._json({'error': 'Risorsa non disponibile.'}, 404)
        except (ValueError, KeyError, RecursionError, OverflowError) as exc:
            self._json({'error': str(exc)}, 400)
        except RuntimeError as exc:
            self._json({'error': str(exc)}, 409)
        except (ConnectionError, TimeoutError):
            raise
        except Exception:
            traceback.print_exc()
            self._json({'error': 'Errore locale. Consulta la console di Skycrome.'}, 500)

    def do_GET(self):
        try:
            self._process()
        except (ConnectionError, TimeoutError):
            pass  # The page closed, or the browser discarded an obsolete preview.

    do_POST = do_HEAD = do_GET


class _Server(ThreadingHTTPServer):
    daemon_threads = False  # server_close waits for workers before Session.close.

    def __init__(self, session, port):
        self._active = set()
        self._lock = threading.Lock()
        super().__init__(('127.0.0.1', port), _Handler)
        self.session = session
        self.base = '/' + secrets.token_urlsafe(24) + '/'
        self.authority = '127.0.0.1:' + str(self.server_port)
        self.url = 'http://' + self.authority + self.base

    def process_request(self, request, client_address):
        with self._lock:
            self._active.add(request)
        super().process_request(request, client_address)

    def shutdown_request(self, request):
        with self._lock:
            self._active.discard(request)
        super().shutdown_request(request)

    def server_close(self):
        # Wake idle browser pre-connections and unfinished uploads on dismissal.
        with self._lock:
            for connection in self._active:
                try:
                    connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
        super().server_close()


def make_server(session, port=0):
    """The caller owns the session and closes it after exiting the server context."""
    return _Server(session, port)


def _pythonista_on_mac():
    """An iOS app running on a Mac can still report an iOS platform."""
    try:
        from objc_util import ObjCClass
        process = ObjCClass('NSProcessInfo').processInfo()
    except (ImportError, AttributeError, OSError, RuntimeError, TypeError, ValueError):
        return False
    for selector in ('isiOSAppOnMac', 'isMacCatalystApp'):
        try:
            if getattr(process, selector)():
                return True
        except (AttributeError, OSError, RuntimeError, TypeError, ValueError):
            continue  # Older iOS versions do not expose both selectors.
    return False


def _open_safari(url):
    # Pythonista's default browser can be another embedded WebView.
    # A rejected handoff must leave the printed loopback address usable.
    try:
        import webbrowser
        webbrowser.get('safari').open(url)
    except Exception:
        pass


def _show(server):
    try:
        import ui
    except ImportError:
        ui = None
    if hasattr(ui, 'WebView'):
        view = ui.WebView()
        view.name = 'Skycrome 3.2.0-beta6'
        view.background_color = '#090d14'
        view.load_url(server.url)
        try:
            view.present('fullscreen', title_bar_color='#090d14', title_color='#dbeaff')
        except TypeError:
            view.present('fullscreen')
        view.wait_modal()
        return True
    import webbrowser
    if sys.platform in ('ios', 'iphoneos') or 'juno' in sys.modules:
        webbrowser.open(server.url)
    else:
        webbrowser.open_new(server.url)
    return False


def run(argv=None):
    from contextvars import copy_context
    return copy_context().run(_run, argv)


def _run(argv):
    # Parse the language before argparse handles --help, in either order.
    early = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    codes = [code for code, _ in language_options()]
    early.add_argument('--lang', choices=codes)
    options, _ = early.parse_known_args(argv)
    if options.lang:
        use_language(options.lang)
    parser = argparse.ArgumentParser(description='Skycrome 3.2.0-beta6', add_help=False)
    flags = parser.add_argument_group(tr('Opzioni'))
    flags.add_argument('-h', '--help', action='help', help=tr('Mostra la guida ed esci'))
    flags.add_argument('--no-browser', action='store_true', help=tr('Stampa l’indirizzo senza aprire la pagina'))
    flags.add_argument('--mac', action='store_true', help=tr('Usa Safari e i selettori del browser su Mac'))
    flags.add_argument('--port', type=int, default=0, help=tr('Porta locale, 0 per scelta automatica'))
    flags.add_argument('--root', type=Path, help=tr('Cartella dell’archivio'))
    flags.add_argument('--lang', choices=codes, help=tr('Lingua per questa sessione'))
    args = parser.parse_args(argv)
    if not 0 <= args.port <= 65535:
        parser.error(tr('Porta fuori intervallo.'))
    from skymobile.session import Session
    mac = args.mac or _pythonista_on_mac()
    session = Session(root=args.root.expanduser().resolve() if args.root else None,
                      browser_only=mac)
    if args.lang:
        session.language = args.lang
    try:
        with make_server(session, args.port) as server:
            worker = threading.Thread(target=server.serve_forever, args=(.12,), daemon=True)
            worker.start()
            try:
                if mac and not args.no_browser:
                    print(tr('Lascia Pythonista in esecuzione. Se Safari non si apre, copia in Safari l’indirizzo qui sotto.'))
                print(server.url, flush=True)
                if mac and not args.no_browser:
                    _open_safari(server.url)
                if mac or args.no_browser or not _show(server):
                    while worker.is_alive():
                        worker.join(.5)
            except KeyboardInterrupt:
                pass
            finally:
                server.shutdown()
                worker.join()
    finally:
        session.close()
