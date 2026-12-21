"""Rilevamento e interpolazione stellare sugli stack lineari."""

import numpy as np

from cielo.algorithms.filters import _gauss, _mad, _max_filter, _smoothstep, _wave_blur
from cielo.arrays import _luma


def _lin_points(a, scale, noise):
    return _lin_points_tuned(a, scale, noise, {})


def _lin_points_tuned(a, unit, dark, advanced):
    """Point-source support from positive peaks and their radial falloff.
    Scale refers to the current sampling, with 1 at ~2k on the long side.
    """
    scale,noise=unit,dark
    y=_luma(a)
    h,w=y.shape
    small=_gauss(y,max(.58,.50*scale))
    response=small-_wave_blur(small,max(2,round(2.5*scale)))
    x0=max(2,round(2.0*scale))
    peak=(small==_max_filter(small,x0))
    cut=max(.01,4.35*_mad(response[::3,::3]))
    # Adjust detection, not the footprint inferred from the physical noise.
    select=cut*(advanced.get('star_threshold',100)/100.)
    jy,ix=np.where(peak & (response>select))
    best=np.argsort(response[jy,ix])[::-1][:30000]
    jy,ix=jy[best],ix[best]
    del peak
    m=np.zeros_like(y)
    pm=np.zeros_like(y)
    footprint=np.zeros_like(y)
    sources=[]
    t=np.arange(12)*np.pi/6.
    def ring(r):
        yy=np.clip(jy[:,None]+np.rint(r*np.cos(t)).astype(int),0,h-1)
        xx=np.clip(ix[:,None]+np.rint(r*np.sin(t)).astype(int),0,w-1)
        return small[yy,xx]
    bg=np.median(ring(max(4.,4.7*scale)),axis=1)
    val=small[jy,ix]
    amp=val-bg
    fall=ring(max(2.,2.15*scale))-bg[:,None]
    keep=(amp>select)&(amp>.52*bg)&(response[jy,ix]>.38*amp)
    keep&=(np.median(fall,axis=1)<.43*amp)&(np.sum(fall>.64*amp[:,None],axis=1)<4)
    outer=np.median(ring(max(7.,8.5*scale)),axis=1)
    for i in np.flatnonzero(keep):
        x,y0=int(ix[i]),int(jy[i])
        if footprint[y0,x]>.46:
            continue
        r=max(1.6,scale*(2.07+.50*np.log1p(amp[i]/(2.*cut))))
        # Limit the footprint inside bright extended emission.
        r=min(r,scale*(3.25+.58*np.log1p(amp[i]/max(cut,bg[i]))))
        if amp[i]>45*cut and bg[i]<.08*amp[i]:
            r*=1.+.84*float(_smoothstep(np.log10(amp[i]/(45*cut))/1.8))
        # A luminous surround that does not fade like a stellar wing
        # indicates a star embedded in a nebula. Keep that mask compact.
        if outer[i]>9.0*noise and bg[i]<2.1*outer[i]:
            r=min(r,scale*2.80)
        n=int(np.ceil(r*1.35))
        xs=slice(max(x-n,0),min(w,x+n+1))
        ys=slice(max(y0-n,0),min(h,y0+n+1))
        core=small[y0-1:y0+2,x-1:x+2]
        if core.shape==(3,3):
            mass=np.maximum(core-bg[i],0.)
            sx=(mass[:,2].sum()-mass[:,0].sum())/max(1e-8,mass.sum())
            sy=(mass[2].sum()-mass[0].sum())/max(1e-8,mass.sum())
        else:
            sx=sy=0.
        sources.append((float(x+sx),float(y0+sy)))
        dist=np.hypot((np.arange(ys.start,ys.stop)-y0-sy)[:,None],np.arange(xs.start,xs.stop)-x-sx)
        wt=_smoothstep((1.32-dist/r)*1.61)
        np.maximum(m[ys,xs],wt,out=m[ys,xs])
        pk=np.max(y[max(0,y0-1):y0+2,max(0,x-1):x+2])-bg[i]
        np.maximum(pm[ys,xs],pk*wt,out=pm[ys,xs])
        core_radius=max(.94,scale*(.92+.11*np.log1p(amp[i]/cut)))
        aperture=np.exp(-.6*(dist/core_radius)**2)
        np.maximum(footprint[ys,xs],aperture,out=footprint[ys,xs])
    return m,(pm,footprint),sources


def _lin_stars(a,mask,unit):
    # Interpolate locally in the smallest B-spline aperture containing
    # enough unmasked samples. Distant bright objects must not leak into
    # the shadows through the top level of the pyramid.
    sel=mask>0
    q=1.-mask
    q**=4
    weights=[]
    left=np.ones_like(mask[sel])
    for i in range(max(4,int(np.ceil(np.log2(unit)))+4)):
        q=_wave_blur(q,1<<i)
        v=q[sel]
        alpha=left*_smoothstep((v-.02)/.32)
        if q.min()>.36:
            alpha=left
        weights.append(alpha/np.maximum(v,1.e-6))
        left=left-alpha
        if q.min()>.36:
            break
    stars=np.zeros_like(a)
    for c in range(3):
        q=a[...,c]*(1-mask)**4
        value=np.zeros_like(left)
        for i,k in enumerate(weights):
            q=_wave_blur(q,1<<i)
            value+=q[sel]*k
        stars[...,c][sel]=(a[...,c][sel]-value)*mask[sel]
    return stars
