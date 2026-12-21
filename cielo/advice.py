"""Diagnosi locale indipendente dalla UI. Nessuna regolazione modifica il raster."""
import numpy as np

from cielo.algorithms.astrometry import solve_field
from cielo.algorithms.kind import _emission_measurements, classify_frame
from cielo.algorithms.retry_field import retry_field
from cielo.catalog import _AT_TARGETS
from cielo.profiles import _profiles_for, _at_style


def try_solve_field(rgb, progress):
    """Automatic analysis is optional to rendering. Never contact an external service."""
    try:
        plate = solve_field(rgb, progress)
        if plate['status'] != 'solved':
            retry = retry_field(rgb, progress)
            if retry['status'] == 'solved':
                plate = retry
    except (ValueError, ArithmeticError, np.linalg.LinAlgError, MemoryError) as error:
        progress('Risoluzione locale non riuscita · ' + str(error))
        plate = dict(status='unsolved')
    if plate['status'] != 'solved':
        progress('Nessuna corrispondenza affidabile nel catalogo locale.')
    return plate


def analyze_frame(rgb, info, progress=print, plate=None):
    """One analysis per loaded raster. Return a metadata copy and reusable solution."""
    if plate is None:
        plate = try_solve_field(rgb, progress)
    solved = plate.get('status') == 'solved'
    target = plate.get('target') if solved else None
    scan = classify_frame(rgb, info, plate)
    scan.update(status=plate.get('status'), target=target, matches=plate.get('matches', 0),
                check_count=plate.get('check_count', 0), rms_px=plate.get('rms_px'),
                catalogue_type=_AT_TARGETS[target][2] if target in _AT_TARGETS else None)
    if scan['linear'] is None:
        scan['default_linear'] = bool(info.get('linear'))
    else:
        scan['default_linear'] = bool(scan['linear'])
    # Measure emission only on photographic inputs, including those for which
    # the local catalogue has no match. Manual type changes reuse the scan.
    if not scan['default_linear'] and scan['catalogue_type'] in ('HII','Neb','Cl+N','SNR','PN',None):
        measures = _emission_measurements(rgb)
        if measures is not None:
            scan['emission'] = measures
    annotated = dict(info, analysis=scan, field_target=target)
    return select_frame_type(annotated), plate


def select_frame_type(info, linear=None, mosaic=None):
    """None restores the estimate. A change of interpretation never re-solves the field."""
    scan = info['analysis']
    used = scan['default_linear'] if linear is None else bool(linear)
    panels = scan['mosaic'] if mosaic is None else bool(mosaic)
    result = dict(info, linear=used, linear_override=linear, mosaic_override=mosaic,
                  mosaic_estimate=panels)
    if info.get('format') == 'TIFF' and info.get('bits') == 16:
        result.update(tiff_mode='linear' if used else 'developed', tiff_auto_selected=linear is None)
    name, reason = recommend_profile(result)
    result.update(suggested_profile=name, suggestion_reason=reason)
    return result


def recommend_profile(info):
    """Select a profile compatible with both the field and the measured image."""
    profiles = _profiles_for(info)
    first = next(iter(profiles))
    scan = info.get('analysis', {})
    target = info.get('field_target') if scan.get('status') == 'solved' else None
    family = _AT_TARGETS[target][2] if target in _AT_TARGETS else None
    linear = bool(info.get('linear'))
    panels = info.get('mosaic_estimate')
    special = profiles[first].get('field_auto', False)
    if special and _at_style(target) != 'mosaico' and panels is not False:
        return first, 'Il TIFF lineare ha un profilo specifico per ' + target + '.'
    if panels:
        if special:
            return first, 'Il profilo corregge il fondo del mosaico prima dello stretch.'
        if not linear:
            return 'Mosaico / cielo urbano', 'Corregge il fondo per zone su una foto già sviluppata.'
        # A linear FITS/PNG still needs the target-specific standard preset.
        name, reason = recommend_profile(dict(info, mosaic_estimate=False))
        return name, reason + ' Il modello per mosaici lineari richiede un TIFF a 16 bit.'
    evidence = scan.get('emission')
    if 'Emissione adattiva' in profiles and evidence:
        known = family in ('HII','Neb','Cl+N','SNR','PN')
        strong = (evidence['red_fraction'] >= .065 and evidence['red_dn'] >= 24
                  and evidence['bright_fraction'] >= .002)
        if evidence.get('mixed_emission') and (known or strong):
            return 'Emissione adattiva', ('Emissione rossa e luce diffusa più fredda nello stesso campo. '
                                           'Trattamento misto con protezione delle stelle colorate.')
        if (family == 'SNR' or (evidence['wide_core'] and (known or strong))):
            why = ('Emissione rossa coerente nel {:.0f}% delle zone. '
                   'Contrasto e colore stimati sul livello diffuso.').format(
                        100 * evidence['red_fraction'])
            if evidence['wide_core']:
                why += ' La stella più estesa richiede una riduzione separata.'
            return 'Emissione adattiva', why
    if family == 'G':
        return 'Galassia / equilibrato', 'La galassia richiede un trattamento del segnale diffuso e dei colori senza enfasi sul rosso.'
    if target == 'M45' or (family == 'RfN' and target != 'IC2177'):
        return 'Pleiadi / nebulosa a riflessione', 'Privilegia la luce riflessa e mantiene le stelle più presenti.'
    if family in ('OCl', 'GCl', '*Ass', '*', '**'):
        return 'Delicato', 'Per un campo a prevalenza stellare conviene ridurre meno le stelle.'
    if family == 'DrkN':
        return 'Delicato', 'Una curva moderata protegge i passaggi scuri della nube.'
    if special and panels is None and (not family or target == 'M42'):
        return first, 'Mantiene il trattamento abituale del fondo per questo TIFF lineare.'
    if family in ('HII', 'Neb', 'Cl+N', 'SNR', 'PN') or target == 'IC2177':
        return 'Nebulosa intensa', 'Il campo contiene una nebulosa. Il profilo valorizza il segnale diffuso e riduce le stelle.'
    if special and panels is False:
        return 'Delicato', 'Campo singolo senza soggetto certo. Si parte con regolazioni moderate.'
    return 'Delicato', 'Soggetto incerto. Si parte con regolazioni moderate e si evita di amplificare il rosso.'
