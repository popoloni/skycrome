"""Registro della sessione e diagnosi dell'ultima interruzione, anche dalla 2.4.0."""

import os
import sys


def _peak_memory_mb():
    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        # Bytes on Darwin/iOS, kilobytes on Linux. This is a process high-water mark.
        return int(peak / (2 ** 20 if sys.platform in ('darwin', 'ios') else 1024))
    except Exception:
        return -1


def _journal_memory():
    current = ''
    # No safe portable source of current RSS on iOS. Never substitute ru_maxrss.
    if sys.platform.startswith('linux'):
        try:
            with open('/proc/self/statm', encoding='ascii') as handle:
                pages = int(handle.read().split()[1])
            current = ', RSS attuale {} MB'.format(pages * os.sysconf('SC_PAGE_SIZE') // 2**20)
        except (OSError, ValueError, IndexError, AttributeError):
            pass
    peak = _peak_memory_mb()
    text = 'memoria max {} MB'.format(peak) if peak >= 0 else 'memoria max n.d.'
    return text + current


def _journal_clean(text):
    """Mask named secrets even in errors or logs written by older versions."""
    import re
    return re.sub(r"""(?i)(\b(?:api[_ -]?key|password|token|authorization|chiave[ _-]?api)\b["']?\s*[:=]\s*(?:bearer\s+)?["']?)[^\s"',;&}]+""",
                  r'\1[omesso]', text)


def _journal_replace(path, text):
    """Do not truncate an existing record if writing the new copy fails."""
    import tempfile
    handle = tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=str(path.parent),
                                         prefix='.diario_', delete=False)
    try:
        with handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(handle.name, str(path))
    finally:
        try:
            os.unlink(handle.name)
        except FileNotFoundError:
            pass


class _Journal(object):
    """One local file per installation, plus the latest interrupted block."""
    ENDINGS = ('FINE', 'ANNULLATA', 'ERRORE')

    def __init__(self, root):
        self.path = root / 'diagnostica.log'
        self.snapshot = root / 'ultima_interruzione.txt'
        self.error = ''
        self._running = False

    def _problem(self, action, path, error):
        self.error = 'Impossibile {} {} ({}).'.format(action, path.name, type(error).__name__)

    def _read(self, path):
        try:
            return path.read_text(encoding='utf-8', errors='replace')
        except FileNotFoundError:
            return ''
        except OSError as error:
            self._problem('leggere', path, error)
            return ''

    def read_text(self):
        """Read the entire retained diary, exposing a storage failure to the UI."""
        body = _journal_clean(self._read(self.path))
        if self.error:
            body += ('\n' if body else '') + self.error + '\n'
        return body

    def write(self, kind, text=''):
        import datetime
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            stamp = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            text = _journal_clean(' '.join(str(text).split()))[:600]
            line = '{} | {} | {} | {}\n'.format(stamp, kind, text, _journal_memory())
            with open(str(self.path), 'ab+') as handle:
                # A force quit may have left a partial UTF-8 line.
                if handle.tell():
                    handle.seek(-1, os.SEEK_END)
                    if handle.read(1) != b'\n':
                        handle.write(b'\n')
                handle.write(line.encode('utf-8', errors='replace'))
                handle.flush()
                if kind == 'INIZIO':
                    self._running = True
                elif kind in self.ENDINGS:
                    self._running = False
                os.fsync(handle.fileno())
        except Exception as error:
            self._problem('scrivere', self.path, error)

    @staticmethod
    def _event(line):
        # The message may itself contain separators, even strings like "| FINE |".
        parts = line.split(' | ', 2)
        return parts[1] if len(parts) == 3 else ''

    def interrupted(self):
        """Only report an unfinished last session on launch, never a dismissed one."""
        last = None
        for line in reversed(self._read(self.path).splitlines()):
            event = self._event(line)
            if event in self.ENDINGS:
                return None
            if event == 'INIZIO':
                return _journal_clean(last or line)
            if event and not last:
                last = line
        return None

    def _previous_block(self):
        """Find the most recent unfinished or previously acknowledged run."""
        lines = self._read(self.path).splitlines()
        end = len(lines)
        closed = self._running
        for index in range(len(lines)-1, -1, -1):
            event = self._event(lines[index])
            if event == 'INIZIO':
                if not closed:
                    return _journal_clean('\n'.join(lines[index:end])) + '\n'
                end, closed = index, False
            elif event in self.ENDINGS:
                # 2.4.0 closed a failed session like this before starting a new one.
                if event == 'ANNULLATA' and ' | ANNULLATA | sessione precedente segnalata' in lines[index]:
                    end, closed = index, False
                else:
                    closed = True
        return ''

    def last_interruption(self):
        """Return historical context, excluding the current diagnostic menu."""
        return self._previous_block() or _journal_clean(self._read(self.snapshot))

    def archive_interruption(self):
        """Freeze the last failure before recording its acknowledgement or rotating."""
        text = self._previous_block()
        if text and text != self._read(self.snapshot):
            try:
                _journal_replace(self.snapshot, text)
            except OSError as error:
                self._problem('salvare', self.snapshot, error)
        return text

    def trim(self, keep=600):
        # If snapshot creation failed, keep the full diary for another launch.
        if self.error:
            return
        try:
            lines = self._read(self.path).splitlines(True)
            if keep > 0 and len(lines) > keep:
                _journal_replace(self.path, ''.join(lines[-keep:]))
        except OSError as error:
            self._problem('ridurre', self.path, error)


_JOURNAL = [None]


def _diary(kind, text=''):
    if _JOURNAL[0] is not None:
        _JOURNAL[0].write(kind, text)
