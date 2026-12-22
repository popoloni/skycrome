"""Diario mobile compatibile con la classica, con memoria del processo e attività."""
from datetime import datetime
from functools import lru_cache
import os
import sys
import threading

from cielo.journal import (_Journal as ClassicJournal, _journal_clean,
                           _journal_replace, _peak_memory_mb)


@lru_cache(maxsize=1)
def _mach_api():
    """Use only the current task's port. No request for another process."""
    import ctypes as c
    library = c.CDLL(None)
    task = c.c_uint32.in_dll(library, 'mach_task_self_')
    query = library.task_info
    query.argtypes = [c.c_uint32, c.c_int32, c.c_void_p, c.POINTER(c.c_uint32)]
    query.restype = c.c_int32
    return task, query


def _mach_rss():
    import ctypes as c
    task, query = _mach_api()
    # XNU mach/task_info.h, MACH_TASK_BASIC_INFO (20). The first three
    # 64-bit fields are virtual size, resident size and max resident size.
    # The kernel expects the buffer length in units of natural_t (32 bits).
    info = (c.c_uint64 * 6)()
    words = c.sizeof(info) // c.sizeof(c.c_uint32)
    count = c.c_uint32(words)
    if task.value and query(task.value, 20, info, c.byref(count)) == 0 and count.value == words:
        return info[1] // 2**20, info[2] // 2**20
    return -1, -1


def _journal_memory():
    """Both values refer to this process only. Neither is an iOS memory limit."""
    current = peak = -1
    try:
        if sys.platform in ('darwin', 'ios'):
            current, peak = _mach_rss()
        elif sys.platform.startswith('linux'):
            with open('/proc/self/status', encoding='ascii', errors='replace') as handle:
                for line in handle:
                    if line.startswith('VmRSS:'):
                        current = int(line.split()[1]) // 1024
                    elif line.startswith('VmHWM:'):
                        peak = int(line.split()[1]) // 1024
    except Exception:
        # Some builds do not expose ctypes / Mach. Never present the
        # ru_maxrss high-water mark as a measurement of current memory.
        pass
    if peak < 0:
        peak = _peak_memory_mb()

    def size(value):
        return '{} MiB'.format(value) if value >= 0 else 'n.d.'

    return 'RSS attuale {}, memoria max {}'.format(size(current), size(peak))


def complete_log(log, last):
    """Include older archived records once, even across a rotation boundary."""
    if not last or last.rstrip('\n') in log:
        return log
    previous = last.splitlines()
    current = log.splitlines()
    # Retention cuts only from the beginning of the diary. Look for an
    # exact line overlap rather than deduplicating repeated real operations.
    for count in range(min(len(previous), len(current)), 0, -1):
        if previous[-count:] == current[:count]:
            previous = previous[:-count]
            break
    return ''.join(line + '\n' for line in previous) + log


class _Journal(ClassicJournal):
    """Track operations independently from the lifetime of the WebView."""
    IDLE = ClassicJournal.ENDINGS + ('PRONTA', 'RIPOSO', 'VISTA', 'SALVATA',
                                    'CONDIVISA', 'AVVISO')
    LIMIT = 600
    BATCH = 64

    def __init__(self, root):
        super().__init__(root)
        self._lock = threading.RLock()
        self._remaining = 0

    def _read(self, path):
        with self._lock:
            return super()._read(path)

    def trim(self, keep=LIMIT):
        with self._lock:
            if self.error or keep < 1:
                return
            rows = self._read(self.path).splitlines(True)
            if len(rows) <= keep:
                return
            tail = rows[-keep:]
            # A user can adjust hundreds of sliders without ever restarting.
            # Keep the launch marker so a later interruption remains detectable.
            if self._running and keep > 1 and not any(self._event(r) == 'INIZIO' for r in tail):
                for row in reversed(rows[:-keep]):
                    if self._event(row) == 'INIZIO':
                        tail[0] = row
                        break
            try:
                _journal_replace(self.path, ''.join(tail))
            except OSError as error:
                self._problem('ridurre', self.path, error)

    def write(self, kind, text=''):
        try:
            with self._lock:
                if not self._remaining:
                    self.trim(self.LIMIT - self.BATCH)
                    self._remaining = self.BATCH
                self.path.parent.mkdir(parents=True, exist_ok=True)
                stamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                text = _journal_clean(' '.join(str(text).split()))[:600]
                line = '{} | {} | {} | {}\n'.format(stamp, kind, text, _journal_memory())
                with self.path.open('ab+') as handle:
                    if handle.tell():
                        handle.seek(-1, os.SEEK_END)
                        if handle.read(1) != b'\n':
                            handle.write(b'\n')
                    handle.write(line.encode('utf-8', errors='replace'))
                    handle.flush()
                    self._remaining -= 1
                    if kind == 'INIZIO':
                        self._running = True
                    elif kind in ('FINE', 'ERRORE'):
                        self._running = False
                    os.fsync(handle.fileno())
        except Exception as error:
            self._problem('scrivere', self.path, error)

    def _sessions(self):
        """Yield launch blocks newest first, ignoring malformed trailing bytes."""
        rows = self._read(self.path).splitlines()
        end = len(rows)
        last = None
        for index in range(len(rows) - 1, -1, -1):
            event = self._event(rows[index])
            # A late WebView notification must not change the worker's last state.
            if not event or event == 'UI':
                continue
            if last is None:
                last = index
            if event == 'INIZIO':
                yield rows[last], rows[index:end]
                end, last = index, None

    def interrupted(self):
        for last, _ in self._sessions():
            return None if self._event(last) in self.IDLE else _journal_clean(last)
        return None

    def _previous_block(self):
        sessions = self._sessions()
        if self._running:
            next(sessions, None)
        for last, lines in sessions:
            # Older versions added an acknowledgement after an interruption.
            if ' | ANNULLATA | sessione precedente segnalata' in last:
                lines = lines[:lines.index(last)]
            elif self._event(last) in self.IDLE:
                continue
            return _journal_clean('\n'.join(lines)) + '\n'
        return ''
