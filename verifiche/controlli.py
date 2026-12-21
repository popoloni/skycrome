"""Verifica di ampiezza, pendenza, rumore del cielo e dettaglio su rampe artificiali."""
from margini import profilo, misure
import numpy as np


def prova():
    rng=np.random.default_rng(23)
    x=np.arange(211)
    for w in (12,24,48,72,108):
        for gain in (10,20,40):
            prof=18+gain*np.clip(.5+(x-105)/w,0,1)
            img=np.broadcast_to(prof[None,:,None],(51,len(x),3))
            width,step,amp=profilo(img,(5,25,205,25))
            assert abs(width-w)<1
            assert abs(step-800/w)<1.e-6
            assert abs(amp-gain)<1.e-6
    clean=np.broadcast_to(img[0:1],(201,211,3)).copy()
    baseline=misure(clean,[(5,25,205,25)],[(1,60,40,190)],(170,60,210,190))
    dirty=clean.copy()
    dirty[60:190,1:40,:]+=rng.normal(0,5,(130,39,1))
    dirty[60:190:2,170:210,:]+=6
    noisy=misure(dirty,[(5,25,205,25)],[(1,60,40,190)],(170,60,210,190))
    assert 4.7<noisy['sigma_cielo']<5.3 and baseline['sigma_cielo']==0
    assert noisy['dettaglio_3px']>4 and baseline['dettaglio_3px']==0
    print('15 rampe verificate a 3 contrasti. Controlli di rumore e dettaglio superati.')


if __name__=='__main__':prova()
