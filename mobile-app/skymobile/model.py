"""Fotogramma di lavoro Skycrome. Nessuno stato globale della sessione o della UI."""

from copy import deepcopy
from pathlib import Path
import re
import tempfile

import numpy as np
from PIL import Image

from cielo import api
from . import preferences, refinement
from cielo.algorithms.tone import _display_parameters, _render_linear_layers
from cielo.arrays import _luma
from cielo.controls import _IOS_MODULES
from cielo.presets import _DEMO_EXTRAS
from cielo.learning.features import extract_features
from cielo.learning.recovery import recover
from cielo.learning.predictor import fallback, suggest


def read_mobile(path, staging, max_side=2048):
    """Stesso adattatore per File e per il callback di load_photo_asset."""
    def decode(payload):
        import ui
        return ui.Image.from_data(payload, 1.0)

    path, staging = Path(path), Path(staging)
    staging.mkdir(parents=True, exist_ok=True)
    pixels, info = api.load_mobile_frame(path, staging, decode, max_side=max_side)
    info.update(api.read_hints(path))
    if max_side == 1280 and not api.native_tiff_size(info):
        info.setdefault('warnings', []).append(
            'Modalità leggera. Anche il risultato ha il lato lungo limitato a 1280 px.')
    return pixels, info


def _products(info, plate):
    fmt, bits = info.get('format'), int(info.get('bits', 8))
    defaults = dict(layers=False, compare=False, solve=False, master=False,
                    png16=fmt == 'TIFF' and bits == 16)
    available = dict(layers=True, compare=True, solve=plate.get('status') == 'solved',
                     master=fmt == 'FITS' and bool(info['linear']),
                     png16=fmt in ('PNG', 'FITS', 'TIFF') and abs(bits) > 8)
    return defaults, available


def _modules(profile):
    return [m for m in _IOS_MODULES if m != 'Fondo mosaico' or profile.get('mosaic')]


def _ratio(value, key):
    # bool è una sottoclasse di int. Non accettare gli interruttori come quantità.
    if type(value) not in (int, float) or not 0 <= value <= 1:
        raise ValueError('Intensità non valida per ' + key)
    return value


def _unchanged(value, original):
    # JSON.stringify invia 0.0 e 1.0 come interi, ma mantiene distinti i booleani.
    numeric = (int, float)
    if type(original) in numeric:
        return type(value) in numeric and value == original
    return type(value) is type(original) and value == original


def _options(profile, linear, module, changes):
    if not isinstance(changes, dict):
        raise ValueError('Regolazioni non valide.')
    if module is not None and (not isinstance(module, str) or module not in _modules(profile)):
        raise ValueError('Modulo non disponibile per questo profilo.')
    selected = (api.single_module_options(profile, linear, module)
                if module else dict(profile))
    visible = {field['key']:field['type'] for field in api.control_fields(selected, linear, module)}
    for key, value in changes.items():
        if key == 'noise_amount' or visible.get(key) == 'number':
            _ratio(value, key)
            if key not in selected or not _unchanged(value, selected[key]):
                selected[key] = value
        elif visible.get(key) == 'switch':
            if type(value) is not bool:
                raise ValueError('Interruttore non valido per ' + key)
            selected[key] = value
        elif key in ('advanced', 'finish', 'diffuse_finish', 'stars_finish'):
            if not isinstance(value, dict):
                raise ValueError('Regolazioni non valide per ' + key)
            validate = api.advanced_settings if key == 'advanced' else api.finish_settings
            try:
                clean = validate(value)
            except OverflowError:
                raise ValueError('Valore fuori intervallo per ' + key) from None
            # Conserva la forma sparsa della ricetta, comprese le curve.
            selected[key] = {k: clean[k] for k in value}
        else:
            # Una ricetta completa include i flag interni del profilo. Un modulo
            # può ricevere la copia del profilo intero oppure quella già isolata.
            # Non reinserire i valori inattivi nella bozza del modulo.
            legal = any(key in base and _unchanged(value, base[key])
                        for base in (selected, profile))
            if not legal:
                raise ValueError('Parametro non modificabile nel profilo scelto.')
    return selected


class Frame:
    """Un solo raster sorgente e una soluzione locale riutilizzabile per tutte le revisioni."""

    def __init__(self, rgb, info, plate, stem):
        self.rgb = rgb
        self.info = info
        self.plate = plate
        self._personal = None
        self._adaptive_cache = {}
        self._recovered = None
        self.stem = Path(str(stem).replace('\\', '/')).name or 'Foto'
        self._parked = False
        self.native_path = None

    def park(self, work):
        """Lascia recuperabile la sorgente senza tenerla tutta in RAM in fase di scelta."""
        if self._parked or self.rgb.nbytes < 4 * 1024**2:
            return
        # An anonymous temporary file remains mapped until the array dies.
        # Map only AFTER a complete write. If storage is full or mmap isn't
        # supported, keep the old in-memory array and continue the import.
        old = self.rgb
        try:
            with tempfile.TemporaryFile(dir=str(work)) as f:
                for y in range(0, len(old), 32):
                    block = old[y:y+32].tobytes(order='C')
                    if f.write(block) != len(block):
                        raise OSError('Scrittura incompleta')
                f.flush()
                view = np.memmap(f, mode='c', dtype=old.dtype, shape=old.shape)
                self.rgb = np.asarray(view)
                self._parked = True
        except (OSError, ValueError, ImportError, AttributeError, MemoryError):
            pass

    @classmethod
    def load(cls, path, staging, max_side=2048, progress=print):
        pixels, info = read_mobile(path, staging, max_side)
        frame = cls.from_rgb(pixels, info, Path(path).stem, progress)
        frame._personal = preferences.match(path, info)
        return frame

    @classmethod
    def from_rgb(cls, rgb, info, stem, progress=print):
        # I lettori di cielo restituiscono già float32. Evita una seconda copia.
        rgb = np.asarray(rgb, dtype=np.float32)
        if rgb.ndim != 3 or rgb.shape[-1] != 3 or min(rgb.shape[:2]) < 24:
            raise ValueError('Serve un fotogramma RGB di almeno 24 pixel per lato.')
        info = dict(info, warnings=list(info.get('warnings', ())))
        info.setdefault('working_size', rgb.shape[1::-1])
        personal = info.pop('_private_vote', None)
        info, plate = api.analyze_frame(rgb, info, progress=progress)
        frame = cls(rgb, info, plate, stem)
        frame._personal = personal
        return frame

    def _type(self, linear, mosaic):
        if any(value is not None and type(value) is not bool for value in (linear, mosaic)):
            raise ValueError('Tipo di fotogramma non valido.')
        return api.select_frame_type(deepcopy(self.info), linear, mosaic)

    def features(self, info):
        # Never change Classic's field report, profile, type or WCS. A recovered
        # identity is only evidence for matching an adaptive example.
        scan = info.get('analysis') or {}
        scale = self.plate.get('arcsec_per_pixel')
        if scan.get('status') == 'unsolved' and not info.get('linear'):
            if self._recovered is None:
                self._recovered = recover(self.rgb, info)
            if self._recovered:
                scan = {**scan, **self._recovered}
                scale = scan['arcsec_per_pixel']
        return extract_features(self.rgb, dict(info, analysis=scan, arcsec_per_pixel=scale))

    def _adaptive(self, info, base):
        # One small cached suggestion per interpretation, no work on slider events.
        key = (info['linear'], info.get('mosaic_estimate'), info['suggested_profile'])
        if key not in self._adaptive_cache:
            try:
                features = self.features(info)
                result = suggest(features, base)
                if result['accepted'] and self._recovered:
                    result['recovered_target'] = features['target']
                _options(base, info['linear'], None, result['options'])
            except (ValueError, ArithmeticError, MemoryError):
                result = fallback(base, 'unsupported')
            self._adaptive_cache[key] = result
        return deepcopy(self._adaptive_cache[key])

    def describe(self, linear=None, mosaic=None):
        """Genera una bozza autonoma e serializzabile senza rileggere i pixel."""
        info = self._type(linear, mosaic)
        scan = info['analysis']
        profiles = api.profiles_for(info)
        linear = info['linear']
        fields, module_options, module_fields = {}, {}, {}
        for name, profile in profiles.items():
            fields[name] = api.control_fields(profile, linear)
            module_options[name], module_fields[name] = {}, {}
            for module in _modules(profile):
                opts = api.single_module_options(profile, linear, module)
                module_options[name][module] = opts
                module_fields[name][module] = api.control_fields(opts, linear, module)

        outputs, available = _products(info, self.plate)
        warnings = [re.sub(r'(?<!\w)(?:[A-Za-z]:)?[/\\][^\s]+', '…', str(msg))
                    for msg in info.get('warnings', ())]
        return dict(
            name=self.stem, width=self.rgb.shape[1], height=self.rgb.shape[0],
            nativeSize=api.native_tiff_size(info) if self.native_path is not None else None,
            linear=bool(linear), mosaic=bool(info['mosaic_estimate']),
            linear_estimate=scan['linear'], mosaic_estimate=scan['mosaic'],
            linear_override=info['linear_override'], mosaic_override=info['mosaic_override'],
            linear_reason=scan['linear_reason'], mosaic_reason=scan['mosaic_reason'],
            target=info.get('field_target'), matches=int(scan.get('matches') or 0),
            scale=self.plate.get('arcsec_per_pixel'), solved=available['solve'],
            rms_px=scan.get('rms_px'), check_count=int(scan.get('check_count') or 0),
            format=info.get('source_format') or info.get('format', 'RGB'), bits=int(info.get('bits', 8)),
            reason=info['suggestion_reason'], suggested=info['suggested_profile'],
            adaptive=self._adaptive(info, profiles[info['suggested_profile']]),
            vespera02=refinement.proposal(self, info.get('linear_override'), mosaic, '02C'),
            vespera02d=refinement.proposal(self, info.get('linear_override'), mosaic, '02D'),
            vespera=preferences.proposal(self, self._personal, info.get('linear_override'), mosaic),
            profiles=profiles, fields=fields, modules=list(_IOS_MODULES),
            module_options=module_options, module_fields=module_fields,
            outputs=outputs, available=available, warnings=warnings,
            examples=list(_DEMO_EXTRAS), tags=list(api.preset_hints(info)))

    def resolve(self, recipe):
        """Convalida lato motore, senza fidarsi dei valori nascosti dal client."""
        if not isinstance(recipe, dict) or set(recipe) - {'profile','linear','mosaic','module','options','refine'}:
            raise ValueError('Ricetta non valida.')
        if 'refine' in recipe:
            refinement.require(self, recipe)
        info = self._type(recipe.get('linear'), recipe.get('mosaic'))
        profiles = api.profiles_for(info)
        profile = recipe.get('profile', info['suggested_profile'])
        if not isinstance(profile, str) or profile not in profiles:
            raise ValueError('Profilo non disponibile per questo tipo di immagine.')
        opts = _options(profiles[profile], info['linear'], recipe.get('module'), recipe.get('options', {}))
        return info, opts

    def _outputs(self, info, outputs):
        defaults, available = _products(info, self.plate)
        if not isinstance(outputs, dict) or set(outputs) - set(defaults):
            raise ValueError('Selezione dei prodotti non valida.')
        for name, enabled in outputs.items():
            if type(enabled) is not bool or (enabled and not available[name]):
                raise ValueError('Prodotto non disponibile per questa immagine: ' + name)
            defaults[name] = enabled
        return defaults

    def render(self, recipe, outputs, staging, progress=print):
        """Riparti sempre dall'ingresso. Usa una cartella di lavoro per revisione."""
        info, opts = self.resolve(recipe)
        outputs = self._outputs(info, outputs)
        staging = Path(staging)
        staging.mkdir(parents=True, exist_ok=True)
        spec = refinement.require(self, recipe) if 'refine' in recipe else None
        if spec and spec['kind'] != 'settings':
            result = refinement.develop(self, spec, info, opts, outputs, staging, progress)
        else:
            result = api.render_revision(self.rgb, info, opts, outputs, staging, progress,
                                         plate=dict(self.plate))
        if spec:
            details = dict(area=spec['area'], method=spec['kind'], working_size=spec['size'])
            if 'amount' in spec:
                details['amount'] = spec['amount']
            result[-1]['vespera_' + recipe['refine']] = details
        if outputs['compare']:
            progress('Preparazione del confronto…')
            api.save_preview(api.comparison_image(self.rgb, info, result[0], result[-1]),
                             staging / 'confronto.png')
        return result

    def publish(self, recipe, outputs, staging, render, root):
        """Conserva i prodotti confermati con lo stesso schema della versione classica."""
        info, opts = self.resolve(recipe)
        outputs = self._outputs(info, outputs)
        profile = recipe.get('profile', info['suggested_profile'])
        module = recipe.get('module')
        mode = 'Automatico' if opts == api.profiles_for(info)[profile] else 'Personalizza'
        if module:
            mode = 'Modulo singolo'
        final, diffuse, stars, _, report = render
        report = dict(report, png16_requested=outputs['png16'])
        # La mappa annota la sua copia della soluzione nel rapporto del TIFF.
        plate = dict(self.plate)
        if 'astrometry' in report:
            report['astrometry'] = plate
        return api.publish_session(Path(root) if root is not None else None, Path(staging), self.stem, profile, mode, module,
                                   info, opts, outputs, plate, final, diffuse, stars, report)

    def original(self, linear=None):
        """Anteprima 8 bit. Per gli stack applica una sola curva globale senza ritocchi."""
        if linear is None:
            linear = self.info['linear']
        if linear:
            # Stima robusta della curva con memoria limitata anche per i mosaici.
            step = max(1, (max(self.rgb.shape[:2]) + 1023) // 1024)
            params = _display_parameters(_luma(self.rgb[::step, ::step]))
        image = np.empty(self.rgb.shape, dtype=np.uint8)
        for start in range(0, len(image), 64):
            rows = slice(start, start+64)
            strip = self.rgb[rows].copy()
            if linear:
                y = _luma(strip)
                strip, _ = _render_linear_layers(strip, np.zeros_like(strip), y, y, params)
            np.clip(strip, 0., 1., out=strip)
            np.rint(strip * 255., out=strip)
            image[rows] = strip
        return Image.fromarray(image)

    def map(self, render):
        if self.plate.get('status') != 'solved':
            raise ValueError('Nessuna soluzione locale per questo campo.')
        # draw_map annota il conteggio delle etichette nel dizionario ricevuto.
        return api.draw_map(render[0], dict(self.plate))
