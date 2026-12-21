"""Indizi facoltativi dal file. Nessuna lettura dei pixel o copia di testo libero."""

import re
from PIL import Image

from cielo.formats.fits import _header_value


def _hint_cards(stream):
    """Inspect only the start of the primary FITS header, skipping COMMENT and HISTORY."""
    cards = {}
    for _ in range(32):
        block = stream.read(2880)
        if len(block) != 2880:
            break
        for offset in range(0, 2880, 80):
            card = block[offset:offset+80].decode('ascii', 'replace')
            key = card[:8].strip()
            if key == 'END':
                return cards
            if card[8:10] == '= ':
                cards[key] = _header_value(card)
    return cards


def _hint_decode(cards, descriptions):
    """Prefer explicit indicators. Exposure counts and Bayer mosaics are unrelated."""
    signals = {'linear': set(), 'mosaic': set()}
    for key, raw in cards.items():
        key = str(key).upper()
        value = str(raw).strip().upper()
        if key in ('MOSAIC', 'MOSAICED', 'LINEAR', 'STRETCH', 'STRETCHD'):
            if value in ('T', 'TRUE', 'YES', 'F', 'FALSE', 'NO', '1', '0'):
                yes = value in ('T', 'TRUE', 'YES', '1')
                label = 'mosaic' if key.startswith('MOSAIC') else 'linear'
                signals[label].add(not yes if key.startswith('STRETCH') else yes)
            elif key == 'STRETCH' and value in ('NONE', 'LINEAR', 'ASINH', 'LOG', 'HISTOGRAM'):
                signals['linear'].add(value in ('NONE', 'LINEAR'))
        elif key in ('NPANELS', 'N_PANELS') and re.fullmatch('[1-9][0-9]{0,4}', value):
            signals['mosaic'].add(int(value) > 1)
        elif key in ('TRANSFER', 'TRCFUNC', 'ENCODING'):
            if value in ('LINEAR', 'SRGB', 'STRETCHED', 'LOG', 'ASINH'):
                signals['linear'].add(value == 'LINEAR')

    for text in descriptions:
        text = str(text)[:2048].lower()
        if not re.search(r'\b(?:bayer|cfa|pattern|demosaic)\b', text):
            if re.search(r'\b(?:no|non|senza|not)\s+(?:a\s+)?(?:mosaic|mosaico|covalens)\b'
                         r'|\b(?:mosaic|mosaico|covalens)(?: mode)?\s*[:=]?\s*(?:false|off|no|0)\b', text):
                signals['mosaic'].add(False)
            elif re.search(r'\b(?:covalens|photometricmosaic|gradientmergemosaic|'
                           r'mosaic mode|mosaic capture|mosaico astronomico)\b'
                           r'|^\s*(?:mosaic|mosaico)\s*$'
                           r'|\b(?:mosaic|mosaico)\s*[:=]\s*(?:true|yes|on|1)\b', text):
                signals['mosaic'].add(True)
    return {key + '_hint': next(iter(values)) if len(values) == 1 else None
            for key, values in signals.items() if values}


def read_hints(path):
    """Best effort. Absent or unsupported metadata must not block an already valid input."""
    try:
        with open(path, 'rb') as stream:
            if stream.read(8) == b'SIMPLE  ':
                stream.seek(0)
                cards = _hint_cards(stream)
                return _hint_decode(cards, [cards.get('CREATOR', ''), cards.get('SWCREATE', '')])
        with Image.open(path) as image:
            tags = image.tag_v2 if image.format == 'TIFF' else image.getexif()
            text = [tags.get(270, ''), tags.get(305, ''), image.info.get('Description', ''),
                    image.info.get('Software', '')]
            cards = {key: value for key, value in image.info.items()
                     if str(key).upper() in ('MOSAIC', 'LINEAR', 'TRANSFER', 'NPANELS')}
            if image.format == 'PNG':
                if 'srgb' in image.info or image.info.get('gamma') in (0.45455, 0.45454):
                    cards['ENCODING'] = 'SRGB'
                elif image.info.get('gamma') == 1.0:
                    cards['ENCODING'] = 'LINEAR'
            hints = _hint_decode(cards, text)
            if str(tags.get(272, '')).strip().lower().startswith('vespera'):
                hints['vespera_hint'] = True
            return hints
    except Exception:
        # Pillow on iOS may lack the decoder used by the native photo picker.
        return {}
