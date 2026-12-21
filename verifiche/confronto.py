"""Confronto riproducibile con foto reali e codice modulare di Skycrome.

Dalla radice del progetto, su desktop con Pillow e NumPy
    python verifiche/confronto.py --foto /percorso/foto --tiff /percorso/tiff --uscita /percorso/risultati

I due percorsi di origine sono cartelle. La tabella CAMPI riporta i nomi dei file.
Ogni elaborazione parte dal fotogramma intero. I ritagli sono applicati solo
dopo lo sviluppo e non subiscono ridimensionamento né interventi fotografici.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cielo import api
from tests.reference import Cielo_DWARF_v2_4_5 as frozen


# Soggetto, origine, nome, descrizione, rettangolo PIL, due controlli in evidenza,
# differenze rispetto al profilo suggerito dalla risoluzione locale.
CAMPI = [
    ('NGC2264', 'foto', 'stacked.webp', 'Nebulosa Cono', (350, 0, 1118, 592),
     (('Segnale debole','faint_lift'), ('Rossi','sat_red')),
     dict(advanced=dict(star_size=89, star_light=91, protect_stars=25,
                        preserve_faint=35, sky_denoise=25, sky_softness=45,
                        faint_lift=65, local_small=25, local_medium=30, sat_red=12,
                        sat_cyan=10, red_hue=-4, suppress_green=25),
          diffuse_finish=dict(rgb=[31, 76, 144, 198]))),
    ('IC443', 'foto', 'stacked(1).webp', 'Nebulosa Medusa', (632, 192, 1400, 864),
     (('Dettagli piccoli','local_small'), ('Riduzione aloni','halo_reduction')),
     dict(advanced=dict(star_size=84, star_light=88, protect_stars=30, halo_reduction=40,
                        fine_detail=25, ring_guard=35, local_small=45, local_medium=38,
                        sky_denoise=30, faint_lift=34, sat_red=-8, sky_target=24),
          diffuse_finish=dict(rgb=[32, 70, 141, 197]))),
    ('M33', 'foto', 'stacked.jpeg', 'Galassia del Triangolo', (576, 164, 1344, 932),
     (('Vividezza','vibrance'), ('Temperatura','temperature')),
     dict(advanced=dict(star_size=86, star_light=88, protect_stars=30, star_color=117,
                        sky_denoise=20, sky_softness=25, vibrance=38, temperature=-22,
                        sat_blue=16, tint=8, local_small=16, local_medium=42, local_large=38,
                        faint_lift=30, highlights=22),
          diffuse_finish=dict(rgb=[30, 65, 145, 202]))),
    ('M42', 'tiff', 'IMG_6083.TIF', 'Nebulosa di Orione', (0, 208, 768, 824),
     (('Compressione alte luci','highlights'), ('Segnale debole','faint_lift')),
     dict(advanced=dict(star_size=91, star_light=93, protect_stars=30, sky_softness=45,
                        faint_lift=55, highlights=64, local_small=35, local_medium=45,
                        temperature=-8, vibrance=22, sat_cyan=15, sat_blue=18,
                        sky_target=21, ring_guard=35),
          diffuse_finish=dict(rgb=[32, 69, 132, 190]))),
]


OSSERVAZIONI = {
    'NGC2264': 'Il velo rosso intorno al Cono appare più luminoso. '
               'Anche la grana nel gas tenue è più evidente.',
    'IC443': 'Il bordo superiore e i filamenti della Medusa hanno più contrasto. '
             'La stella luminosa sulla destra conserva un nucleo visibile.',
    'M33': 'I bracci esterni sono più freddi e la zona centrale più chiara. '
           'Con la vividezza aumenta anche il colore della grana residua.',
    'M42': 'Il nucleo appare meno brillante e la nebulosità periferica più chiara. '
           'La compressione delle luci non ricostruisce eventuali dati saturi.',
}


def quiet(message):
    pass


def read(app, src):
    pixels, info = app.load_frame(str(src))
    info.update(app.read_hints(src))
    info, plate = app.analyze_frame(pixels, info, progress=quiet)
    profile = info['suggested_profile']
    return pixels, info, plate, app.profiles_for(info)[profile]


def render(app, frame, changes, crop):
    rgb, info, plate, opts = frame
    result, diffuse, stars, sources, report = app.process_frame(
        rgb, info, {**opts, **changes}, plate=plate, progress=quiet)
    if report['version'] != app.VERSION:
        raise AssertionError('Versione di elaborazione errata')
    if not np.array_equal(np.asarray(result), np.asarray(diffuse, dtype=np.int16) + np.asarray(stars)):
        raise AssertionError('I due livelli non ricompongono il risultato')
    if crop[2] > result.width or crop[3] > result.height:
        raise ValueError('Ritaglio oltre i limiti del raster')
    digest = {k: sha256(im.tobytes()).hexdigest() for k, im in
              zip(('finale', 'diffuso', 'stelle'), (result, diffuse, stars))}
    # Misure descrittive in RGB di visualizzazione. Non sono flussi fotometrici.
    y = np.asarray(diffuse.crop(crop)) @ [0.2126, 0.7152, 0.0722]
    stats = dict(sha256_rgb=digest, somma_esatta=True, sorgenti=len(sources),
                 luminanza_diffuso_p50_p95_p99=np.percentile(y, [50, 95, 99]).round(2).tolist(),
                 somma_rgb_stelle=int(np.asarray(stars.crop(crop)).sum()))
    return result.crop(crop), stats


def compare(job):
    row, src = job
    target, _, name, _, box, _, changes = row
    frame = read(api, src)
    rgb, info, plate, opts = frame
    before = sha256(rgb.tobytes()).digest()
    profile = info['suggested_profile']
    if info['field_target'] != target:
        raise ValueError(f"{name} · atteso {target}, ottenuto {info['field_target']}")
    print(f'{target} · {profile} · Automatico', flush=True)
    automatic, a = render(api, frame, {}, box)
    print(f'{target} · Regolazioni personalizzate', flush=True)
    if sha256(rgb.tobytes()).digest() != before:
        raise AssertionError(f'{target} · originale modificato durante lo sviluppo')
    # Salva e riapri la ricetta con la stessa API del menu Preset.
    with TemporaryDirectory() as work:
        api.save_preset({**opts, **changes}, info, target, *api.preset_hints(info), folder=work)
        saved, = api.list_presets(info, folder=work)
        restored = api.apply_preset(opts, info, saved)
    if restored != {**opts, **changes}:
        raise AssertionError(f'{target} · parametri diversi dopo la riapertura del preset')
    edited, b = render(api, frame, restored, box)
    if automatic.tobytes() == edited.tobytes():
        raise AssertionError(f'{target} · ritaglio invariato')
    print(f'{target} · Controllo con la 2.4.5', flush=True)
    reference = read(frozen, src)
    if profile != reference[1]['suggested_profile'] or opts != reference[3]:
        raise AssertionError(f'{target} · profilo automatico diverso dalla 2.4.5')
    _, baseline = render(frozen, reference, {}, box)
    if a['sha256_rgb'] != baseline['sha256_rgb']:
        raise AssertionError(f'{target} · differenza numerica rispetto alla 2.4.5')
    delta = round(100. * (b['somma_rgb_stelle']/a['somma_rgb_stelle'] - 1.), 2)
    diff = np.abs(np.asarray(edited, dtype=np.int16) - np.asarray(automatic))
    source_digest = sha256()
    with src.open('rb') as original:
        for chunk in iter(lambda: original.read(1024*1024), b''):
            source_digest.update(chunk)
    stats = dict(campo=target, file=name, sha256_file=source_digest.hexdigest(),
                 formato=info['format'], lineare=bool(info['linear']),
                 mosaico=info['mosaic_estimate'], corrispondenze=plate['matches'],
                 dimensioni=list(frame[0].shape[:2][::-1]), ritaglio=list(box), profilo=profile,
                 opzioni_auto=opts, modifiche=changes, automatico=a, personalizzato=b,
                 automatico_identico_245=True, preset_riaperto_identico=True,
                 osservazione=OSSERVAZIONI[target], variazione_somma_rgb_stelle_percento=delta,
                 scarto_assoluto_medio_rgb=round(float(diff.mean()), 3))
    print(f"{target} · 2.4.5 identica · somma RGB stelle {delta:+.2f}% · "
          f"scarto medio {stats['scarto_assoluto_medio_rgb']}", flush=True)
    return automatic, edited, stats


def font(size, bold=False):
    for family in ('OpenSans-', 'DejaVuSans', 'Arial'):
        suffix = {'OpenSans-': ('Regular', 'Semibold'), 'DejaVuSans': ('', '-Bold'),
                  'Arial': ('', ' Bold')}[family][bold]
        try:
            return ImageFont.truetype(family + suffix + '.ttf', size)
        except OSError:
            pass
    raise OSError('Installa Open Sans, DejaVu Sans oppure Arial per creare la tavola.')


def panel(samples):
    margin, gutter, head, caption, foot = 48, 16, 188, 90, 92
    column = 768
    right = margin + column + gutter
    width = right + column + margin
    height = head + foot + sum(a.height + caption for a, _, _ in samples)
    page = Image.new('RGB', (width, height), '#0e141e')
    pen = ImageDraw.Draw(page)
    white, grey, accent = '#f0f4fb', '#a8bbce', '#78e1d3'
    def label(x, y, text, size, color, bold=False, anchor='lm'):
        pen.text((x, y), text, color, font(size, bold), anchor=anchor)

    label(margin, 64, 'Skycrome', 47, white, True)
    label(width-margin, 66, f'VERSIONE   {api.VERSION}     /     RITAGLI   1:1', 23, grey, True, 'rm')
    pen.line((margin, 119, width-margin, 119), fill='#38485b', width=2)
    label(margin, 161, 'Automatico', 31, white, True)
    label(right, 161, 'Regolazioni personalizzate', 31, accent, True)
    top = head
    for row, (auto, tuned, stats) in zip(CAMPI, samples):
        target, _, _, name, _, controls, _ = row
        values = stats['modifiche']['advanced']
        description = '     /     '.join(f'{title}  {values[k]}%' for title, k in controls)
        description = description.replace('-', '−')
        target = target.replace('NGC', 'NGC ').replace('IC', 'IC ')
        label(margin, top+45, target, 27, accent, True)
        label(margin+175, top+45, name, 27, white)
        label(right, top+45, description, 25, grey)
        top += caption
        page.paste(auto, (margin, top))
        page.paste(tuned, (right, top))
        top += auto.height
    label(margin, top+43, 'Stesso profilo e stessa area in ogni coppia. A destra sono indicati due dei parametri modificati.', 23, grey)
    return page


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('foto', 'tiff', 'uscita'):
        parser.add_argument('--'+key, type=Path, required=True)
    parser.add_argument('--processi', type=int, default=1, choices=range(1, 5))
    args = parser.parse_args()
    jobs = [(row, (getattr(args, row[1])/row[2]).resolve()) for row in CAMPI]
    for _, path in jobs:
        if not path.is_file():
            raise FileNotFoundError(path)
    if args.processi == 1:
        samples = list(map(compare, jobs))
    else:
        with ProcessPoolExecutor(args.processi) as pool:
            samples = list(pool.map(compare, jobs))
    args.uscita.mkdir(parents=True, exist_ok=True)
    page = panel(samples)
    page.save(args.uscita/'Skycrome_Confronto_2_5_0.jpg', quality=97, subsampling=0, optimize=True)
    report = dict(versione=api.VERSION, riferimento=frozen.VERSION,
                  metodo='Analisi locale indipendente nelle due versioni. Ogni variante riparte dallo '
                         'stesso raster di lavoro con lato lungo al massimo di 2048 px. '
                         'La variante personalizzata usa il preset salvato e riaperto in una cartella temporanea. '
                         'Gli hash RGB sono calcolati sui tre raster a 8 bit interi prima del ritaglio. '
                         'Le altre misure sui pixel riguardano il solo ritaglio prima della codifica JPEG. '
                         'Le coordinate indicano sinistra, alto, destra e basso, estremi finali esclusi. '
                         'La somma RGB delle stelle è la somma dei codici di visualizzazione del livello '
                         'stellare. Non misura il numero di stelle visibili né la luminosità fisica.',
                  immagini=[r[2] for r in samples])
    (args.uscita/'comparison.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    main()
