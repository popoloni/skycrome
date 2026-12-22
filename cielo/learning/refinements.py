"""Schema shared by offline paired reviews and the opt-in TIFF reader."""

SLOTS = {'02C': 'refinement', '02D': 'refinement_02d'}
METHODS = {'02C': ('settings', 'classic-core', 'edge', 'chroma'), '02D': ('wings',)}


def _recipe(value):
    keys = {'linear', 'mosaic', 'module', 'profile', 'options'}
    return (isinstance(value, dict) and value.keys() <= keys
            and isinstance(value.get('profile'), str) and value['profile']
            and isinstance(value.get('options'), dict)
            and (value.get('linear') is None or value['linear'] is True)
            and value.get('mosaic') is None and value.get('module') is None)


def _number(x, low, high):
    return type(x) in (float, int) and low <= x <= high


def checked(row, version):
    """Return one complete validated local recipe, or reject it without a fallback blend."""
    if not isinstance(version, str) or version not in SLOTS:
        raise ValueError('Unknown review')
    if not isinstance(row, dict) or row.get('choice') not in ('A', 'B', 'classic'):
        raise ValueError('Missing base choice')
    item = row.get(SLOTS[version])
    if not isinstance(item, dict) or item.get('kind') not in METHODS[version]:
        raise ValueError('Missing or invalid refinement')
    size = item.get('size')
    if (not isinstance(size, list) or len(size) != 2 or
            not all(type(v) is int and v >= 24 for v in size) or max(size) != 2048):
        raise ValueError('Invalid review dimensions')
    if not _recipe(item.get('recipe')) or item.get('area') not in ('gradient', 'background', 'colour', 'transition'):
        raise ValueError('Invalid base development')
    if item['kind'] == 'settings':
        return item
    # The edge masks were evaluated at this one working size only.
    if size != [2048, 1536] or not _recipe(item.get('sky')):
        raise ValueError('Invalid paired development')
    sky = item.get('precondition')
    if (not isinstance(sky, dict) or sky.keys() != {'edge', 'core', 'reg'}
            or not _number(sky['core'], -1, 2) or not _number(sky['edge'], -1, 2)
            or sky['edge'] <= sky['core'] or not _number(sky['reg'], .01, 10)):
        raise ValueError('Invalid sky parameters')
    if version == '02D':
        parent = checked(row, '02C')
        if (parent['kind'] != 'settings' or parent['size'] != size or item['recipe'] != parent['recipe']
                or item['sky'] != item['recipe'] or not _number(item.get('amount'), 0, 1)):
            raise ValueError('Incompatible follow-up')
    elif 'amount' in item:
        raise ValueError('Unknown blend strength')
    return item
