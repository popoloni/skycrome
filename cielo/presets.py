"""Preset locali per le sole regolazioni, senza immagini, coordinate o dati di sessione."""

import json
from pathlib import Path
import tempfile
import unicodedata
import uuid

from cielo.algorithms.advanced import advanced_settings
from cielo.algorithms.finish import finish_settings
from cielo.storage import app_folder
from cielo.catalog import _AT_TARGETS
from cielo.controls import _IOS_NUMBERS, _IOS_SWITCHES, control_fields
from cielo.profiles import _at_style, standard_profiles


_PRESET_CURVES = ('finish', 'diffuse_finish', 'stars_finish')
_PRESET_EXTRAS = _PRESET_CURVES + ('noise_amount', 'advanced')
_PRESET_FORMAT = 'Skycrome 1'
_PRESET_READ_FORMATS = (_PRESET_FORMAT, 'Cielo DWARF 1')
_PRESET_LIMIT = 65536


def preset_hints(info):
    """Suggest editable tags from available metadata, without guessing a camera from extension."""
    camera = ' '.join(str(info.get(k) or '') for k in ('camera_make', 'camera_model', 'telescope')).lower()
    scope = 'Qualsiasi'
    if info.get('vespera_hint') or 'vespera' in camera:
        scope = 'Vespera'
    elif 'dwarf' in camera:
        scope = 'DWARF'
    scan = info.get('analysis') or {}
    target = info.get('field_target') or scan.get('target')
    style = _at_style(target)
    kind = scan.get('catalogue_type')
    if not kind and target in _AT_TARGETS:
        kind = _AT_TARGETS[target][2]
    family = {'galassia':'Galassia', 'riflessione':'Nebulosa a riflessione',
              'emissione':'Nebulosa a emissione'}.get(style)
    if not family:
        family = {'G':'Galassia', 'SNR':'Resto di supernova', 'RfN':'Nebulosa a riflessione',
                  'HII':'Nebulosa a emissione', 'PN':'Nebulosa planetaria',
                  'OCl':'Ammasso', 'GCl':'Ammasso', 'DrkN':'Nebulosa oscura'}.get(kind)
    if not family:
        profile = info.get('selected_profile') or info.get('suggested_profile') or ''
        if profile.startswith(('Emissione', 'Nebulosa')):
            family = 'Nebulosa a emissione'
        elif profile.startswith('Pleiadi'):
            family = 'Nebulosa a riflessione'
        elif profile.startswith('Galassia'):
            family = 'Galassia'
        elif kind in ('Cl+N','Neb'):
            family = 'Nebulosa'
        elif info.get('mosaic_estimate'):
            family = 'Mosaico'
    return scope, family or 'Qualsiasi'


def _preset_folder(folder):
    location = Path(folder) if folder is not None else app_folder() / 'Preset'
    if location.is_symlink():
        raise ValueError('Cartella dei preset non valida.')
    return location


def _preset_label(text):
    if not isinstance(text, str) or any(unicodedata.category(c) in ('Cc','Cs','Cf','Zl','Zp') for c in text):
        raise ValueError('Usa un testo su una sola riga.')
    label = unicodedata.normalize('NFC',text.strip())
    if not 1 <= len(label) <= 64:
        raise ValueError('Nome ed etichette richiedono da 1 a 64 caratteri.')
    return label


def _preset_fields(options, info, module):
    """Use exactly the controls available for this profile on this input."""
    linear = bool(info.get('linear'))
    complete = dict(standard_profiles(linear)['Delicato'], **options)
    # Field visibility depends on profile flags. Leave all value validation to
    # _preset_validate, before an invalid number can reach percentage formatting.
    for key in _IOS_NUMBERS.keys() & complete.keys():
        complete[key] = 0.
    return {f['key'] for f in control_fields(complete, linear, module) if f['key'] in options}


def _preset_validate(data):
    fields = {'format', 'id', 'name', 'telescope', 'subject', 'linear', 'options'}
    if not isinstance(data, dict) or set(data) != fields or data['format'] not in _PRESET_READ_FORMATS:
        raise ValueError('Formato preset non riconosciuto.')
    ident = data['id']
    if (not isinstance(ident,str) or len(ident)!=32 or
            any(char not in 'abcdef0123456789' for char in ident)):
        raise ValueError('Identificatore preset non valido.')
    if type(data['linear']) is not bool or not isinstance(data['options'],dict):
        raise ValueError('Struttura del preset non valida.')
    clean = dict(data)
    for k in ('name','telescope','subject'):
        clean[k] = _preset_label(data[k])
    values = {}
    for key, value in data['options'].items():
        if key in _IOS_NUMBERS or key == 'noise_amount':
            if type(value) not in (int,float) or not 0 <= value <= 1:
                raise ValueError('Intensità non valida nel preset.')
            values[key] = value
        elif key in _IOS_SWITCHES and type(value) is bool:
            values[key] = value
        elif (key in _PRESET_CURVES or key == 'advanced') and isinstance(value,dict):
            validated = advanced_settings(value) if key == 'advanced' else finish_settings(value)
            values[key] = {k:validated[k] for k in value}
        else:
            raise ValueError('Parametro non ammesso nel preset.')
    clean['options'] = values
    return clean


def _preset_read(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError('File preset non valido.')
    with path.open('rb') as source:
        payload = source.read(_PRESET_LIMIT+1)
    if len(payload) > _PRESET_LIMIT:
        raise ValueError('File preset troppo grande.')
    try:
        record = _preset_validate(json.loads(payload.decode('utf-8')))
    except (RecursionError,ValueError,TypeError,OverflowError,KeyError):
        raise ValueError('Il preset è danneggiato o incompatibile.') from None
    if path.name != 'preset-' + record['id'] + '.json':
        raise ValueError('Identificatore diverso dal file di origine.')
    return record


def list_presets(info, folder=None, warnings=None):
    """Order applicable recipes first. An unreadable record never hides other presets."""
    location = _preset_folder(folder)
    if not location.exists():
        return []
    found = []
    for path in location.iterdir():
        if path.name.startswith('preset-') and path.suffix=='.json':
            try:
                found.append(_preset_read(path))
            except (OSError,ValueError):
                if warnings is not None:
                    warnings.append('Preset non leggibile o incompatibile.')
    scope, family = preset_hints(info)
    def rank(row):
        def match(tag, target):
            if target == 'Qualsiasi':
                return 0
            return 0 if tag.casefold()==target.casefold() else (1 if tag=='Qualsiasi' else 2)
        a,b = match(row['telescope'],scope),match(row['subject'],family)
        return a+b, b, row['linear']!=bool(info.get('linear')), row['name'].casefold(), row['id']
    return sorted(found,key=rank)


def _preset_existing(folder, record):
    current = _preset_validate(record)
    path = folder / ('preset-' + current['id'] + '.json')
    if _preset_read(path) != current:
        raise ValueError('Preset modificato. Riapri la lista.')
    return path


def save_preset(options, info, name, telescope, subject, folder=None, module=None, replace=None):
    """Save an editable recipe. Replacing requires the previous record, not a path."""
    keep = _preset_fields(options, info, module) | set(_PRESET_EXTRAS)
    ident = uuid.uuid4().hex if replace is None else _preset_validate(replace)['id']
    record = _preset_validate(dict(format=_PRESET_FORMAT, id=ident, name=name, telescope=telescope,
                                  subject=subject, linear=bool(info.get('linear')),
                                  options={k:v for k,v in options.items() if k in keep}))
    location = _preset_folder(folder)
    location.mkdir(parents=True,exist_ok=True)
    label = ('name','telescope','subject','linear')
    def key(item):
        return tuple(str(item[k]).casefold() for k in label)
    for row in list_presets(info,location):
        if row['id'] != ident and key(row)==key(record):
            raise FileExistsError('Esiste già un preset con questo nome e queste etichette.')
    target = location / ('preset-' + ident + '.json')
    data = json.dumps(record,ensure_ascii=False,indent=2,allow_nan=False).encode('utf-8')
    if len(data)>_PRESET_LIMIT:
        raise ValueError('Preset troppo grande.')
    # The user-visible label is never interpreted as a filesystem path.
    with tempfile.TemporaryDirectory(dir=str(location),prefix='.scrittura_') as work:
        part = Path(work) / 'nuovo.json'
        part.write_bytes(data)
        if replace is not None:
            _preset_existing(location,replace)
        elif target.exists() or target.is_symlink():
            raise FileExistsError('Nome file già usato. Riprova.')
        part.replace(target)
    return record


def apply_preset(options, info, record, module=None, extras_only=False):
    """Overlay compatible settings on a fresh draft, retaining the current field and profile."""
    values = _preset_validate(record)['options']
    changed = dict(options)
    if not extras_only:
        for key in _preset_fields(options,info,module).intersection(values):
            changed[key] = values[key]
    # An absent refinement in a saved recipe means neutral, not a previous edit.
    for key in _PRESET_EXTRAS:
        changed.pop(key,None)
        if key in values:
            changed[key] = values[key]
    return changed


def delete_preset(record, folder=None):
    """Only remove the selected recipe if its contents are still the same."""
    _preset_existing(_preset_folder(folder),record).unlink()


# Optional examples for the classic UI and future clients. Never select one
# because of a catalogue match. Each recipe contains only extra adjustments.
_DEMO_EXTRAS = {'NGC2264': {'advanced': {'star_size': 89,
                          'star_light': 91,
                          'protect_stars': 25,
                          'preserve_faint': 35,
                          'sky_denoise': 25,
                          'sky_softness': 45,
                          'faint_lift': 65,
                          'local_small': 25,
                          'local_medium': 30,
                          'sat_red': 12,
                          'sat_cyan': 10,
                          'red_hue': -4,
                          'suppress_green': 25},
             'diffuse_finish': {'rgb': [31, 76, 144, 198]}},
 'IC443': {'advanced': {'star_size': 84,
                        'star_light': 88,
                        'protect_stars': 30,
                        'halo_reduction': 40,
                        'fine_detail': 25,
                        'ring_guard': 35,
                        'local_small': 45,
                        'local_medium': 38,
                        'sky_denoise': 30,
                        'faint_lift': 34,
                        'sat_red': -8,
                        'sky_target': 24},
           'diffuse_finish': {'rgb': [32, 70, 141, 197]}},
 'M33': {'advanced': {'star_size': 86,
                      'star_light': 88,
                      'protect_stars': 30,
                      'star_color': 117,
                      'sky_denoise': 20,
                      'sky_softness': 25,
                      'vibrance': 38,
                      'temperature': -22,
                      'sat_blue': 16,
                      'tint': 8,
                      'local_small': 16,
                      'local_medium': 42,
                      'local_large': 38,
                      'faint_lift': 30,
                      'highlights': 22},
         'diffuse_finish': {'rgb': [30, 65, 145, 202]}},
 'M42': {'advanced': {'star_size': 91,
                      'star_light': 93,
                      'protect_stars': 30,
                      'sky_softness': 45,
                      'faint_lift': 55,
                      'highlights': 64,
                      'local_small': 35,
                      'local_medium': 45,
                      'temperature': -8,
                      'vibrance': 22,
                      'sat_cyan': 15,
                      'sat_blue': 18,
                      'sky_target': 21,
                      'ring_guard': 35},
         'diffuse_finish': {'rgb': [32, 69, 132, 190]}}}


def example_settings(options, target):
    """Replace only the extra controls with a fresh copy of the demo recipe."""
    if target not in _DEMO_EXTRAS:
        raise ValueError('Esempio non disponibile.')
    recipe = _DEMO_EXTRAS[target]
    result = {k:v for k,v in options.items() if k not in _PRESET_EXTRAS}
    result['advanced'] = dict(recipe['advanced'])
    result['diffuse_finish'] = {'rgb':list(recipe['diffuse_finish']['rgb'])}
    return result
