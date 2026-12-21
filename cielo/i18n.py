"""Offline UI text only. Never translate recipe keys or user-supplied names."""
from contextvars import ContextVar
import locale
import os
from pathlib import Path
import re
import tempfile

from cielo.storage import app_folder
from cielo.locales.engine import ENGINE_EN
from cielo.locales.classic import CLASSIC_EN
from cielo.locales.web import WEB_EN
from cielo.locales.controls import CONTROLS_EN
from cielo.locales.cli import CLI_EN
from cielo.locales.mobile import MOBILE_EN


# Native names are intentional. A language remains recognisable in every UI.
_LANGUAGES = {
    'en': ('English', {**ENGINE_EN, **CLASSIC_EN, **CLI_EN, **MOBILE_EN, **CONTROLS_EN, **WEB_EN}),
    'it': ('Italiano', {}),
}
_LANG = ContextVar('skycrome_language', default=None)
_I18N_FIELD = re.compile(r'\{([a-zA-Z_]\w*)\}')
_I18N_PATTERNS = {}
# Nested labels in engine sentences only. A path or preset called "Stelle" is data.
NESTED_UI_FIELDS = ('details', 'error', 'peak', 'profile', 'reason', 'rss',
                    'source', 'status', 'style', 'title')


def language_options():
    return [(code, entry[0]) for code, entry in _LANGUAGES.items()]


def language_code(value):
    """Match BCP 47 and POSIX locales. Unknown or absent locales use English."""
    code = re.split('[-_.@]', str(value).strip().lower(), 1)[0]
    return code if code in _LANGUAGES else 'en'


def browser_language(header):
    """Match the best supported, non-excluded language in Accept-Language."""
    best, quality = 'en', 0
    for part in header.split(','):
        tag, _, option = part.strip().partition(';')
        code = tag.strip().lower().split('-')[0]
        if code not in _LANGUAGES:
            continue
        try:
            weight = float(option.strip().removeprefix('q=')) if option else 1.0
        except ValueError:
            continue
        if quality < weight <= 1:
            best, quality = code, weight
    return best if header else None


def preferred_language(root=None, hint=None):
    """Store preferences in the local archive, independent of temporary server ports."""
    try:
        path = (Path(root) if root is not None else app_folder()) / 'language.txt'
        if path.is_file() and not path.is_symlink() and path.stat().st_size <= 32:
            code = path.read_text(encoding='ascii').strip()
            if code in _LANGUAGES:
                return code
    except (OSError, UnicodeError):
        pass
    value = os.getenv('SKYCROME_LANG') or hint
    if not value:
        try:
            value = locale.getlocale()[0]
        except (ValueError, locale.Error):
            value = None
    return language_code(value)


def get_language():
    code = _LANG.get()
    if code is None:
        code = preferred_language()
        _LANG.set(code)
    return code


def use_language(code):
    """Set a context-local language without writing to disk."""
    if not isinstance(code, str) or code not in _LANGUAGES:
        raise ValueError('Lingua non disponibile.')
    return _LANG.set(code)


def set_language(code, root=None):
    if not isinstance(code, str) or code not in _LANGUAGES:
        raise ValueError('Lingua non disponibile.')
    folder = Path(root) if root is not None else app_folder()
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=str(folder), delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write((code + '\n').encode('ascii'))
            handle.close()
            temp.replace(folder / 'language.txt')
        finally:
            temp.unlink(missing_ok=True)
    use_language(code)


def translations(code):
    """A partial future catalogue inherits English. Italian uses source strings."""
    if code == 'it':
        return {}
    return {**_LANGUAGES['en'][1], **_LANGUAGES[code][1]}


def message_patterns(code):
    """Adapt already-formatted engine messages without changing the engine API.

    Use the same literal-only templates in Python and the browser. Longer fixed
    text wins over a general pattern. Values in explicit UI templates are opaque.
    """
    if code not in _I18N_PATTERNS:
        patterns = []
        for source, target in translations(code).items():
            parts = _I18N_FIELD.split(source)
            if len(parts) == 1:
                continue
            literals, fields = parts[::2], parts[1::2]
            if not any(literals):
                continue
            pattern = '^' + r'([\s\S]+?)'.join(re.escape(s) for s in literals) + '$'
            patterns.append((sum(map(len, literals)), re.compile(pattern), fields, target))
        _I18N_PATTERNS[code] = sorted(patterns, key=lambda p: -p[0])
    return _I18N_PATTERNS[code]


def tr(message, language=None, _depth=0):
    """Translate a UI message. Format explicit templates *after* lookup."""
    code = language or get_language()
    if code == 'it' or not message or not isinstance(message, str):
        return message
    exact = _LANGUAGES[code][1].get(message, _LANGUAGES['en'][1].get(message))
    if exact is not None:
        return exact
    if _depth < 4 and len(message) <= 2048:
        for _, pattern, fields, target in message_patterns(code):
            match = pattern.fullmatch(message)
            if match:
                values = dict(zip(fields, match.groups()))
                for key in fields:
                    if key in NESTED_UI_FIELDS:
                        values[key] = tr(values[key], code, _depth+1)
                return _I18N_FIELD.sub(lambda m: values[m[1]], target)
    return message
