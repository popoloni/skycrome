"""Sviluppo locale da riga di comando."""

import argparse
from pathlib import Path

from cielo import api as app


def main():
    profili={'campo':'Campo automatico','mosaico':'Mosaico lineare / cielo urbano',
             'galassia':'Galassia / equilibrato','nebulosa':'Nebulosa intensa'}
    parser=argparse.ArgumentParser(description='Skycrome '+app.VERSION+' · Sviluppo astrofotografico locale')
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
        try:
            rgb, info = app.load_native_tiff(str(src))
        except app.NativeTiffError:
            parser.error('Serve un TIFF lineare a 16 bit entro 32 megapixel.')
    else:
        rgb,info=app.load_frame(str(src),2048,tiff_mode='linear' if tiff else 'auto')
        if tiff and (info.get('format')!='TIFF' or info.get('bits')!=16):
            parser.error('Occorre un TIFF lineare a 16 bit.')
        if not tiff and info.get('linear'):
            parser.error('Galassia e nebulosa richiedono una fotografia sviluppata.')
    sol=app.solve_field(rgb) if args.profilo=='campo' or args.solo_campo else None
    if sol is not None:info['field_target']=sol.get('target')
    profiles=app.profiles_for(info)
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
        app.write_json(out/'astrometria.json', sol)
        if sol['status']!='solved':print('Nessuna identificazione affidabile nel catalogo locale.')
    if args.solo_campo:return
    def salva16(arr):
        app.save_tiff16(arr,out/'sviluppo_16bit.tif')
        app.save_png16(arr,str(out/'sviluppo_16bit.png'))
    result=app.process_frame(rgb,info,options,display_sink=salva16 if tiff else None,plate=sol)
    for name,pic in zip(['finale.png','diffuso.png','stelle.png'],result[:3]):
        app.save_png(pic,str(out/name))
    if sol and sol['status']=='solved':
        app.save_png(app.draw_map(result[0],sol),str(out/'mappa.png'))
    report=dict(result[-1],profilo=key)
    app.write_json(out/'profilo.json', report)
    print('Salvato in',out.resolve())


if __name__=='__main__':
    main()
