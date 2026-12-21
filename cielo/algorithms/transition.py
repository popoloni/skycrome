"""Transizione adattiva fra il segnale debole e il cielo."""

import numpy as np

from cielo.algorithms.filters import _broad, _smoothstep
from cielo.arrays import _resize_float


def _sky_wings(base, red, blue, faint, unit, style, sat, ha):
    # Summarize only the low frequency, diffuse signal. Clamp point-like
    # extremes before downsampling so they cannot seed a bright aureole.
    h,w=base.shape
    scale=min(1.,1180./max(w,h))
    dim=max(1,round(w*scale)),max(1,round(h*scale))
    u=max(.45,unit*scale)
    z=_resize_float(np.clip(base/faint,-2.5,4.4),dim)
    r=_resize_float(np.clip(red/faint,-3.6,4.8),dim)
    b=_resize_float(np.clip(blue/faint,-3.6,4.8),dim)
    radius,seed={'galassia':(81.,.16),'riflessione':(69.,.33),
                        'emissione':(58.,.39)}[style]
    local=_broad(z,3.35*u)
    mid=_broad(z,13.*u)
    wide=_broad(z,32.*u)
    # Statistical support from diffuse light on scales wider than a PSF.
    # Measure emission in the sensitive channel, but do not assign a hue.
    proxy=z
    if style=='emissione':proxy=z+.45*r
    if style=='riflessione':proxy=z+.36*b
    evidence=np.clip(proxy,-1.7,2.4)
    band=_broad(evidence,17.*u)
    area=_broad(evidence,39.*u)
    far=_broad(evidence,radius*u)
    confidence=.30*_smoothstep((band+seed*.20)/(1.+seed))+.43*_smoothstep(
            (area+seed*.25)/(.72+seed))+.27*_smoothstep((far+seed*.35)/(.53+seed))
    halo=_broad(np.clip(band-.55*seed,0.,1.7),radius*u)
    del area,far,band,evidence,proxy
    core=.53*local+.32*mid+.15*wide
    strength=_smoothstep((core-.22)/2.)
    total=.2*local+.35*mid+.45*wide+strength*(.5*local-.17*mid-.33*wide)
    pos=.5*(total+np.sqrt(total*total+.34))
    amt=(.080+.920*confidence)*pos+.50*halo
    level=18.28+21.5*np.arcsinh(amt/1.26)
    # Restore a bounded share of the real texture only inside supported regions.
    detail=_broad(z,1.35*u)-local
    level+=.36*np.clip(z-local,-1.,1.)+5.6*confidence*np.clip(detail,-.93,.93)
    # Keep stronger local variations within confirmed emission.
    # In dark lanes, do not impose the diffuse glow of adjacent material.
    structure=_smoothstep((mid-.9)/1.8)*_smoothstep((mid-local-.18)/1.1)
    level-=structure*np.minimum(.45*(level-18.),10.)
    del detail,local,mid,wide,core,total,amt,halo,z
    def tone(res):
        c=_broad(res,9.*u)
        d=_broad(res,27.*u)
        v=.47*c+.53*d+strength*.42*(c-d)
        v+=.12*_broad(res,54.*u)
        return (.018+.982*confidence**1.35)*v*(16.5/(1.+.26*pos))*(.50+.62*sat)
    cr=tone(r)
    cb=tone(b)
    cr*=1.-.34*structure
    cb*=1.-.34*structure
    cg=-(.42*cr+.15*cb)/.43
    rr=ha*_smoothstep((cr-cg)/30.)
    del r,b,strength,structure,pos,confidence
    color=np.stack([cr*(1.+.13*rr),cg-.043*rr*level,cb-.035*rr*level],axis=2)
    color+=level[...,None]
    np.maximum(color,14.,out=color)
    color/=255.
    return color.astype(np.float32,copy=False)


def _apply_wings(out,base,soft,faint,amount):
    h,w=base.shape
    z=base/faint
    window=amount*(1.-_smoothstep((z-.86)/3.52))
    window*=1.-.14*_smoothstep((z-.24)/1.80)
    for k in range(3):
        q=out[...,k]
        q+=window*(_resize_float(soft[...,k],(w,h))-q)
