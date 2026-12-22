"""Private, explicitly requested replay. Never infer a vote for another exposure."""
import hashlib
import json
from pathlib import Path

from cielo.version import VERSION

DB = Path(__file__).with_name('vespera01.json')
SCHEMA = 'skycrome-local-choices-v1'


def match(path, info, db=None):
    """Check original bytes once on load, independently of TIFF decoder and filename."""
    if info.get('format') != 'TIFF' or info.get('bits') != 16:
        return None
    try:
        db = DB if db is None else Path(db)
        if db.is_symlink() or db.stat().st_size > 256*1024:
            return None
        data = json.loads(db.read_text(encoding='utf-8'))
        if data['schema'] != SCHEMA or data['engine'] != VERSION:
            return None
        path = Path(path)
        keys = data['files'].get(str(path.stat().st_size))
        if not keys:
            return None
        digest = hashlib.sha256()
        with path.open('rb') as src:
            for chunk in iter(lambda: src.read(262144), b''):
                digest.update(chunk)
        return keys.get(digest.hexdigest())
    except (OSError, KeyError, TypeError, AttributeError, ValueError, RecursionError, MemoryError):
        return None


def proposal(frame, row, linear, mosaic):
    if not row or mosaic is not None or linear is False:
        return None
    try:
        vote = row['choice']
        if vote == 'none':
            return dict(kind='rejected', choice=vote, recipe=None)
        if vote not in ('A', 'B', 'classic'):
            return None
        recipe = row['recipe']
        if not isinstance(recipe.get('profile'), str) or not isinstance(recipe.get('options'), dict):
            return None
        if (recipe['mosaic'] is not None or recipe['module'] is not None
                or recipe['linear'] is not (None if vote == 'classic' else True)
                or (linear is not None and recipe['linear'] is not linear)):
            return None
        # Resolve against THIS frame before exposing any control or profile to JS.
        info, options = frame.resolve(recipe)
        return dict(kind='chosen', choice=vote, recipe=dict(recipe, options=options))
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, ArithmeticError, MemoryError):
        return None
