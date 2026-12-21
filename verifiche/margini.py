"""Confronto ripetibile fra due sviluppi degli stessi tre TIFF Vaonis.

    python margini.py prima dopo --json misure.json

Le due cartelle devono contenere i livelli diffusi RGB8, senza stelle ridotte,
4586d.png, 6004d.png e 6009d.png. Le immagini devono avere lo stesso campo e
orientamento del TIFF di partenza. I segmenti e i riquadri sono stati scelti
sulla sola versione 2.1.0, prima di esaminare le correzioni. Le misure usano
livelli di visualizzazione. Non sono una calibrazione fotometrica.

Ogni segmento va dal cielo al soggetto e si riferisce a una vista larga 900 px.
Per ogni ascissa si usa la mediana RGB su 21 punti trasversali al segmento.
La curva misura la differenza RMS dei tre canali rispetto al colore locale
del cielo. Una media mobile di 5 px riduce le fluttuazioni fini. In ciascuna
curva si normalizza il segnale tra i percentili 5 e 90. Si riporta la mediana
dei segmenti per ogni campo. La larghezza equivalente integra 6*u*(1-u), con
u limitato fra 0 e 1. Per una rampa lineare a estremi noti l'integrale
continuo restituisce la sua lunghezza. Cresce con la zona dei toni intermedi. La pendenza
misura la maggiore salita su 8 px in punti percentuali di contrasto locale.
Un segnale debole o non monotono può condizionare entrambe le metriche.

Le statistiche del cielo limitano ogni canale ai percentili 0,5 e 99,5 di
ciascuna zona per attenuare i residui stellari. La dispersione della luminosità
usa i pesi RGB 0,2126, 0,7152 e 0,0722. Quella del colore usa gli scarti dei
singoli canali dalla luminosità. Il dettaglio interno è lo scarto RMS tra
pixel a distanza di 3 px nei due assi. È un indicatore di contrasto fine,
sensibile anche al rumore. Va letto insieme ai controlli del
cielo. I valori sono descrittivi e dipendono dai tratti campionati.
"""
import argparse
import json
from pathlib import Path
import numpy as np
from PIL import Image

CAMPI = {
 '4586': ('M31', (3705,2932), [
    (135,215,257,220),(172,313,259,251),(212,375,309,295),
    (265,434,342,334),(323,475,384,377),(416,535,453,427),
    (536,570,562,457),(685,573,595,472),(717,457,595,436),
    (669,354,563,398),(591,264,509,350),(497,200,449,293),
    (367,148,348,256),(243,117,279,226)],
    [(80,62,185,143),(690,96,802,190),(163,535,274,662),(685,541,808,645)],
    (368,289,486,376)),
 '6004': ('M45', (3339,3093), [
    (126,375,238,372),(145,442,233,419),(178,535,244,463),
    (319,574,307,453),(387,552,374,443),(375,505,474,487),
    (432,616,485,507),(559,609,504,497),(635,528,536,465),
    (689,411,587,397),(688,315,565,335),(612,199,533,278),
    (497,124,489,248),(346,157,353,280),(221,215,266,334)],
    [(66,635,163,744),(678,129,811,219),(690,378,820,474),(570,680,707,790)],
    (438,275,541,351)),
 '6009': ('IC 2177', (2489,2111), [
    (421,396,514,368),(480,460,529,392),(558,511,550,393),
    (639,460,585,382),(705,372,595,358),(658,265,578,329),
    (562,202,556,299),(462,229,530,307),
    (197,411,298,395),(246,511,333,454),(315,602,366,507),
    (407,651,414,521),(491,636,488,527),(500,424,454,522),
    (416,370,347,457),(363,287,323,378)],
    [(94,145,205,232),(670,122,795,230),(714,407,823,510),(95,520,192,627)],
    (522,312,599,380)),
}


def vista(path, dim):
    with Image.open(path) as im:
        if im.mode!='RGB' or abs(im.width/im.height - dim[0]/dim[1])>.003:
            raise ValueError(f'Formato o rapporto di aspetto inatteso in {path}')
        small=im.resize((900, round(dim[1]*900/dim[0])),getattr(Image,'Resampling',Image).BOX)
        return np.asarray(small,dtype=np.float32)


def profilo(img, segment):
    a,b=np.reshape(segment,(2,2))
    n=np.linalg.norm(b-a)
    unit=(b-a)/n
    perp=np.array([-unit[1],unit[0]])
    xy=np.linspace(a,b,round(n)+1)[:,None,:]+np.arange(-10,11)[None,:,None]*perp
    x,y=np.rint(xy).astype(int).transpose(2,0,1)
    rgb=np.median(img[y,x],axis=1)
    base=np.median(rgb[:15],axis=0)
    amplitude=np.sqrt(np.mean((rgb-base)**2,axis=1))
    v=np.convolve(amplitude,np.full(5,.2),mode='valid')
    l,h=np.percentile(v,[5,90])
    gain=h-l
    if gain<2:
        raise ValueError(f'Contrasto insufficiente lungo {segment}')
    u=np.clip((v-l)/gain,0,1)
    return 6*np.sum(u*(1-u)),100*np.max(u[8:]-u[:-8]),gain


def campiona(img,box):
    x,y,r,b=box
    return img[y:b,x:r]


def misure(img,lines,sky,high):
    v=np.asarray([profilo(img,line) for line in lines])
    width,slope,contrast=np.median(v,axis=0)
    bg=[]
    for box in sky:
        rgb=campiona(img,box).reshape(-1,3)
        low,hi=np.percentile(rgb,[.5,99.5],axis=0)
        rgb=np.clip(rgb,low,hi)
        Y=rgb@np.array([.2126,.7152,.0722])
        bg.append([np.median(Y),np.std(Y),
                np.sqrt(np.mean(np.var(rgb-Y[:,None],axis=0)))])
    level,noise,color=np.median(bg,axis=0)
    area=campiona(img,high)
    detail=np.sqrt(.5*(np.mean((area[3:]-area[:-3])**2)+np.mean((area[:,3:]-area[:,:-3])**2)))
    return {k:round(float(metric),4) for k,metric in zip(
            ('rampa_px','salita_8px_pct','contrasto','cielo','sigma_cielo',
             'sigma_colore','dettaglio_3px','alte_luci_p95'),
            (width,slope,contrast,level,noise,color,detail,np.percentile(area,95)))}


def run(folder):
    return {name:misure(vista(folder/(key+'d.png'),dim),lines,sky,high)
            for key,(name,dim,lines,sky,high) in CAMPI.items()}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description='Confronta i margini di tre campi')
    parser.add_argument('prima',type=Path)
    parser.add_argument('dopo',type=Path)
    parser.add_argument('--json',type=Path)
    args=parser.parse_args()
    for k in CAMPI:
        with Image.open(args.prima/(k+'d.png')) as im, Image.open(args.dopo/(k+'d.png')) as out:
            if im.size!=out.size:
                parser.error('Dimensioni diverse per '+k)
    res={'prima':run(args.prima),'dopo':run(args.dopo)}
    text=json.dumps(res,indent=2,ensure_ascii=False)
    print(text)
    if args.json:args.json.write_text(text+'\n',encoding='utf-8')
