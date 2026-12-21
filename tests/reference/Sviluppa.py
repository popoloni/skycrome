"""Esecuzione locale su computer con NumPy e Pillow.

    python Sviluppa.py IMG_4586.TIF risultati
    python Sviluppa.py IMG_6004.TIF mappa --solo-campo
    python Sviluppa.py IMG_6009.TIF prove --mobile
"""
import argparse
import json
import struct
from pathlib import Path
import numpy as np
from PIL import Image
import Cielo_DWARF_v2_2_0 as app


def salva_tiff16(rgb, path):
    """TIFF RGB a 16 bit senza perdita, righe dall'alto verso il basso."""
    try:
        from PIL import ImageCms
        profile=ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
    except (ImportError, OSError):
        profile=b''
    h,w=rgb.shape[:2]
    n=11+bool(profile)
    ext=8+2+12*n+4
    first=ext+6+len(profile)
    entries=[(256,4,1,w),(257,4,1,h),(258,3,3,ext),(259,3,1,1),
             (262,3,1,2),(273,4,1,first),(274,3,1,1),(277,3,1,3),
             (278,4,1,h),(279,4,1,6*w*h),(284,3,1,1)]
    if profile: entries.append((34675,7,len(profile),ext+6))
    with open(path,'xb') as f:
        f.write(struct.pack('<2sHIH',b'II',42,8,len(entries)))
        for row in entries:f.write(struct.pack('<HHII',*row))
        f.write(struct.pack('<I3H',0,16,16,16)+profile)
        for k in range(0,h,192):
            values=np.clip(rgb[k:k+192],0.,1.)
            f.write(np.rint(values*65535.).astype('<u2').tobytes())


def main():
    profili={'campo':'Campo automatico','mosaico':'Mosaico lineare / cielo urbano',
             'galassia':'Galassia / equilibrato','nebulosa':'Nebulosa intensa'}
    parser=argparse.ArgumentParser(description='Sviluppo locale di Cielo DWARF 2.2')
    parser.add_argument('sorgente',type=Path)
    parser.add_argument('cartella',type=Path)
    parser.add_argument('--profilo',choices=profili,default='campo')
    parser.add_argument('--solo-campo',action='store_true',help='Salva solo la soluzione JSON')
    parser.add_argument('--mobile',action='store_true',help='Limita il lato maggiore a 2048 px')
    parser.add_argument('--spenta',action='store_true',help='Disattiva deconvoluzione')
    parser.add_argument('--diffuso',type=float,help='Deconvoluzione del diffuso in percentuale')
    parser.add_argument('--stelle',type=float,help='Deconvoluzione delle stelle in percentuale')
    parser.add_argument('--transizione',type=float,help='Transizione cielo 0–100. Nei tre campi dedicati, 0 ripristina la resa di serie della 2.1.0.')
    args=parser.parse_args()
    src=args.sorgente
    out=args.cartella
    tiff=args.profilo in ('campo','mosaico')
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        parser.error('Scegli una nuova cartella o una cartella vuota per evitare sovrascritture.')
    if tiff and not args.mobile:
        with Image.open(src) as im:
            if im.format!='TIFF' or im.width*im.height>32000000:
                parser.error('Serve un TIFF lineare a 16 bit entro 32 megapixel.')
            rgb,info=app._load_tiff_mode(str(src),max(im.size),{'warnings':[]},im,'linear')
    else:
        rgb,info=app.load_frame(str(src),2048,tiff_mode='linear' if tiff else 'auto')
        if tiff and (info.get('format')!='TIFF' or info.get('bits')!=16):
            parser.error('Occorre un TIFF lineare a 16 bit.')
        if not tiff and info.get('linear'):
            parser.error('Galassia e nebulosa richiedono una fotografia sviluppata.')
    sol=app.solve_field(rgb) if args.profilo=='campo' or args.solo_campo else None
    if sol is not None:info['field_target']=sol.get('target')
    profiles=app._profiles_for(info)
    key=next(iter(profiles)) if args.profilo=='campo' else profili[args.profilo]
    options=profiles[key].copy()
    if args.spenta:options['deconvolution']=False
    if not tiff and args.transizione is not None:
        parser.error('Transizione cielo è disponibile su mosaico lineare.')
    for value,k in ((args.diffuso,'deconv_detail'),(args.stelle,'deconv_stars'),(args.transizione,'sky_transition')):
        if value is not None:
            if not 0.<=value<=100.:
                parser.error('Scegli una percentuale compresa tra 0 e 100.')
            options[k]=value/100.
    out.mkdir(parents=True,exist_ok=True)
    if sol is not None:
        (out/'astrometria.json').write_text(json.dumps(sol,indent=2,ensure_ascii=False),encoding='utf-8')
        if sol['status']!='solved':print('Nessuna identificazione affidabile nel catalogo locale.')
    if args.solo_campo:return
    def salva16(arr):
        salva_tiff16(arr,out/'sviluppo_16bit.tif')
        app.save_png16(arr,str(out/'sviluppo_16bit.png'))
    result=app.process_frame(rgb,info,options,display_sink=salva16 if tiff else None,plate=sol)
    for name,pic in zip(['finale.png','diffuso.png','stelle.png'],result[:3]):
        app.save_png(pic,str(out/name))
    if sol and sol['status']=='solved':
        app.save_png(app._nova_draw_map(result[0],sol),str(out/'mappa.png'))
    report=dict(result[-1],profilo=key)
    (out/'profilo.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    print('Salvato in',out.resolve())


if __name__=='__main__':
    main()
