"""Verifica locale della risoluzione astrometrica.

Esegui python verifica_campo.py CARTELLA_TIFF
Metti Skycrome_v2_5_0.py accanto allo script o nella cartella superiore.
Dipendenze esterne NumPy e Pillow. Nessun file sorgente viene modificato.
"""
import argparse
from pathlib import Path
import sys
import numpy as np

sys.path.append(str(Path(__file__).resolve().parent.parent))
import Skycrome_v2_5_0 as a

# Centri di riferimento da una seconda soluzione sullo stack nativo con
# estrazione e adattamento separati, basata sullo stesso catalogo AT-HYG.
# Questi valori sono usati esclusivamente per verificare le risposte.
CAMPI = [
    ('IMG_4586.TIF', 'M31', 10.611268, 41.195366),
    ('IMG_6004.TIF', 'M45', 56.628864, 24.074612),
    ('IMG_6009.TIF', 'IC2177', 106.369746, -10.435229),
]


def esigi(condizione, messaggio):
    if not condizione:
        raise AssertionError(messaggio)


def verifica_wcs(sol):
    """Riproietta le coordinate celesti senza riusare i calcoli del motore."""
    w = sol['wcs']
    cd = np.array([[w['CD1_1'], w['CD1_2']], [w['CD2_1'], w['CD2_2']]])
    pixel_centrale = np.array([w['CRPIX1'], w['CRPIX2']]) - 1
    ar0, de0 = np.radians([w['CRVAL1'], w['CRVAL2']])
    coppie = sol['pairs']
    esigi(len(coppie) == sol['matches'] == len(set(p['id'] for p in coppie)),
          'Stelle di catalogo duplicate o conteggio errato')
    xy = np.array([(p['x'], p['y']) for p in coppie])
    esigi(len(set(map(tuple, xy))) == len(xy), 'Centroidi duplicati')
    ar, de = np.radians([(p['ra_deg'], p['dec_deg']) for p in coppie]).T
    den = np.sin(de0)*np.sin(de) + np.cos(de0)*np.cos(de)*np.cos(ar-ar0)
    est = np.cos(de)*np.sin(ar-ar0)/den
    nord = (np.cos(de0)*np.sin(de)-np.sin(de0)*np.cos(de)*np.cos(ar-ar0))/den
    previsto = np.linalg.solve(cd, np.degrees([est, nord])).T + pixel_centrale
    delta = np.linalg.norm(previsto-xy, axis=1)
    controllo = np.array([p['check'] for p in coppie], dtype=bool)
    esigi(controllo.sum() == sol['check_count'] and controllo.sum() >= 3,
          'Campione di verifica mancante')
    esigi(np.allclose(delta, [p['residual_px'] for p in coppie], atol=1e-5),
          'Residui incoerenti con la proiezione TAN')
    rms = np.sqrt(np.mean(delta[controllo]**2))
    esigi(abs(rms-sol['check_rms_px']) < 1e-5 and rms < 0.6,
          'RMS di verifica elevato o incoerente')
    return cd


def prova(cartella):
    for nome, atteso, ar, de in CAMPI:
        rgb, info = a.load_frame(str(cartella/nome), max_side=1200)
        # Al risolutore arrivano solo i pixel, senza nome né metadati.
        casi = [
            ('diretto', rgb, np.eye(2)),
            ('90°', np.rot90(rgb), np.array([[0, -1], [1, 0]])),
            ('specchio', rgb[:, ::-1], np.diag([-1, 1])),
        ]
        for modo, immagine, inversa in casi:
            s = a.solve_field(immagine, progress=lambda _: None)
            esigi(s['status'] == 'solved' and s['target'] == atteso,
                  f'{nome} {modo} campo inatteso')
            cd = verifica_wcs(s)
            if modo == 'diretto':
                cd0 = cd
            esigi(np.allclose(cd, cd0 @ inversa, atol=2e-6), 'Orientamento errato')
            scarto = 3600*np.hypot((s['ra_deg']-ar)*np.cos(np.radians(de)), s['dec_deg']-de)
            esigi(scarto < 2., 'Centro distante più di 2 secondi d’arco dal riferimento')
            scala = s['arcsec_per_pixel']*max(immagine.shape[:2])/max(info['original_size'])
            esigi(abs(scala-3.0) < .02, 'Scala diversa da quella attesa per i tre TIFF')
            print(f"{atteso:7} {modo:9} {s['matches']:3} stelle, {s['check_count']:2} di controllo, "
                  f"RMS di controllo {s['check_rms_px']:.3f} px, scarto del centro {scarto:.2f}″")
    rng = np.random.RandomState(21)
    vuoto = np.zeros((480, 720, 3), dtype=np.float32)
    rumore = rng.normal(0.20, .01, vuoto.shape).astype(np.float32)
    casuali = rumore.copy()
    y, x = np.indices((7, 7))
    psf = np.exp(-((x-3)**2+(y-3)**2)/3.0)[..., None]
    for _ in range(250):
        r, c = rng.randint(0, 473), rng.randint(0, 713)
        casuali[r:r+7, c:c+7] += rng.uniform(.06, .48)*psf
    for tipo, img in [('vuoto', vuoto), ('rumore', rumore), ('punti casuali', casuali)]:
        sol = a.solve_field(img, progress=lambda _: None)
        esigi(sol['status'] == 'unsolved', f'Falso positivo su {tipo}')
        if tipo == 'punti casuali':
            esigi(sol['detected'] >= 50, 'Test dei punti casuali privo di sorgenti')
        print(f"{tipo:14} {sol['detected']:3} picchi, nessuna identificazione")
    print('Verifica superata su 9 campi con soluzione nota e 3 controlli negativi.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cartella', type=Path, help='Cartella con i tre TIFF originali')
    prova(parser.parse_args().cartella)
