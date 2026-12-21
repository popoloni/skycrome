"""Stima del fondo sugli stack lineari e protezione degli oggetti."""

import math

from PIL import Image
import numpy as np

from cielo.algorithms.background import _sky_surface, _cloud_sky_weight
from cielo.algorithms.filters import _gauss, _max_filter, _smoothstep
from cielo.catalog import _AT_TARGETS
from cielo.profiles import _at_style


def _at_protect(plate,X,Y):
    """Exclude the target from sky sampling. The weights never paint any output pixels."""
    if not plate:return None
    target=plate.get('target')
    style=_at_style(target)
    if style=='mosaico':return None
    obj={o['name']:np.array([o['x'],o['y']]) for o in plate['objects']}
    w,h=plate['working_size']
    p=obj[target]
    if style=='riflessione':
        # The catalogue centre of this cluster is on Alcyone. Use a weighted
        # centre of its measured members to include the wider dust complex.
        members=[obj[k] for k in ('Alcyone','Electra','Maia','Merope','Taygeta','Atlas') if k in obj]
        if len(members)>=3:p=np.mean(members,axis=0)
    if style=='emissione' and 'NGC2335' in obj:
        p=.68*p+.32*obj['NGC2335']
    dx=(X+1)*w/2.-.5-p[0]
    dy=(Y+1)*h/2.-.5-p[1]
    wc=plate['wcs']
    east=(wc['CD1_1']*dx+wc['CD1_2']*dy)*60
    north=(wc['CD2_1']*dx+wc['CD2_2']*dy)*60
    span=min(w,h)*plate['arcsec_per_pixel']/60.
    if style=='galassia':
        pa=math.radians(_AT_TARGETS[target][4])
        long=east*math.sin(pa)+north*math.cos(pa)
        short=east*math.cos(pa)-north*math.sin(pa)
        radius=np.hypot(long/min(58.,.39*span),short/min(23.,.155*span))
        return _smoothstep((radius-.79)/.45)
    radius=np.hypot(east,north)
    if style=='riflessione':
        return _smoothstep((radius-min(33.,.21*span))/min(21.,.13*span))
    return _smoothstep((radius-min(21.,.20*span))/min(16.,.15*span))


def _sky_refine(mids, surface, weights, noise, style):
    """Refine the linear sky on the sampling grid only.

    A coherent, moderately negative residual indicates a possible
    oversubtraction. Re-admit those grid samples, excluding missing
    tiles, strong negative outliers and bright colour excursions.
    In emission fields, downweight the shoulders of extended red
    structures that run beyond the catalogue mask.
    """
    if style not in ('emissione','riflessione'):
        return surface, weights
    dr=mids-surface
    chan=dr/noise
    y=np.array([.42,.43,.15])
    v=(dr@y)/(noise@y)
    neg=-_gauss(np.clip(v,-.4,.4),1.)
    support=_smoothstep((-v-.02)/.10)*_smoothstep((neg-.06)/.10)
    support*=(mids.max(axis=2)>0)*_smoothstep((1.1-np.max(np.abs(chan),axis=2))/.35)
    w=weights
    if style=='emissione':
        excess=_gauss(np.clip(chan[...,0]-.7*chan[...,1]-.3*chan[...,2],-.6,.6),.82)
        mask=_smoothstep((excess-.10)/.18)
        w=w*(1.-.98*_gauss(_max_filter(mask,1),.95))
    w=np.maximum(w,1.5*support)
    if np.mean(w>.25)<.30:
        return surface, weights
    fit=surface
    for _ in range(3):
        fit=_sky_surface(mids,w,fit,12.)
    return fit,w


def _lin_grid(rgb,plate=None,transition=0.,report=None):
    h,w=rgb.shape[:2]
    advanced=(report or {}).get('advanced',{})
    scale=advanced.get('grid_scale',100)/100.
    protection=advanced.get('gradient_protect',0)/100.
    s=max(7,max(h,w)/96,min(h,w)/38)*scale
    nx,ny=max(4,round(w/s)),max(4,round(h/s))
    # Sample same fraction of each tile, independent of resolution.
    n=int(min(35,max(6,s)))
    if scale!=1.:
        # Keep the sample buffer bounded even on full-size TIFF mosaics.
        n=min(n,max(5,int(np.sqrt(2200000/(nx*ny)))))
    x=((np.arange(nx*n)+.5)*w/(nx*n)).astype(int)
    y=((np.arange(ny*n)+.5)*h/(ny*n)).astype(int)
    tiles=rgb[y[:,None],x].reshape(ny,n,nx,n,3).transpose(0,2,1,3,4).reshape(ny,nx,n*n,3)
    # Trim stars and negative outliers in each channel. Avoid ramping
    # quantisation bias across very dark 16-bit backgrounds.
    t=np.sort(tiles,axis=2)
    mids=np.mean(t[:,:,int(.18*n*n):int(.79*n*n)],axis=2,dtype=float)
    sig=.5*(t[:,:,int(.83*n*n)]-t[:,:,int(.16*n*n)])
    noise=np.maximum(.02,np.median(sig,axis=(0,1)))
    ok=mids.max(axis=2)>0
    if ok.sum()<max(8,.32*ok.size):
        raise ValueError("Campioni insufficienti per il fondo lineare.")
    # Estimate initial smooth field from a robust polynomial.
    X,Y=np.meshgrid(np.linspace(-1,1,nx),np.linspace(-1,1,ny))
    A=np.stack([X**i*Y**j for i in range(5) for j in range(5-i)],axis=-1)
    protect=_at_protect(plate,X,Y)
    sky_weight=ok.astype(float) if protect is None else ok*protect
    if protection:
        guard=_cloud_sky_weight(mids,sky_weight>.25,protection)
        candidate=sky_weight*guard
        if np.mean(candidate>.25)>=.31:
            sky_weight=candidate
            if report is not None:
                report['sky_protected_tiles']=int((ok & (guard<.9)).sum())
    w0=sky_weight
    for it in range(7):
        p=np.linalg.lstsq(A[ok]*w0[ok,None],mids[ok]*w0[ok,None],rcond=None)[0]
        surface=A@p
        r=mids-surface
        med=np.median(r[ok],axis=0)
        sc=np.maximum(1.48*np.median(np.abs(r[ok]-med),axis=0),noise*.14)
        err=np.max((r-med)/sc,axis=2)
        w0=sky_weight/(1+(np.maximum(err,0)/2.75)**4)
    weights=w0
    for it in range(6):
        penalty=(5.0 if protect is None else 12.)*(1.+2.*protection)
        surface=_sky_surface(mids,weights,surface,penalty)
        r=mids-surface
        sc=np.maximum(1.48*np.median(np.abs(r[ok]),axis=0),noise*.115)
        err=np.max(r/sc,axis=2)
        neg=np.max(-r/sc,axis=2)
        weights=sky_weight/(1+(np.maximum(err,0)/3.35)**4+(np.maximum(neg,0)/6)**2)
    if protect is not None and plate.get('target')=='M31':
        # Re-admit outer tiles on the periphery, away from the protected disc.
        edge_weight=sky_weight*_smoothstep((np.hypot(X,Y)-.94)/.29)
        weights=np.maximum(weights,edge_weight)
        for step in range(5):
            surface=_sky_surface(mids,weights,surface,.8)
    if protect is not None and transition>0.:
        style=_at_style(plate.get('target'))
        revised,samples=_sky_refine(mids,surface,weights,noise,style)
        if revised is not surface and np.isfinite(revised).all():
            candidate=weights+transition*(samples-weights)
            if np.mean(candidate>.25)>=.30:
                weights=candidate
                surface=surface+transition*(revised-surface)
                if report is not None:report['sky_refit']=True
    return mids,surface,weights,noise,sig


def _lin_map(g,size):
    # Bicubic interpolation with a one-cell linear extrapolation at edges.
    w,h=size
    H,W=g.shape[:2]
    a=np.pad(np.asarray(g,dtype=np.float32),1,mode='edge')
    a[0]=2*a[1]-a[2]
    a[-1]=2*a[-2]-a[-3]
    a[:,0]=2*a[:,1]-a[:,2]
    a[:,-1]=2*a[:,-2]-a[:,-3]
    return np.array(Image.fromarray(a).resize(size,getattr(Image,'Resampling',Image).BICUBIC,
                        box=(1,1,W+1,H+1)),dtype=np.float32)
