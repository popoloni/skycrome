"""Elaborazione del segnale diffuso negli stack lineari."""

import numpy as np

from cielo.algorithms.deconvolution import _inverse_detail
from cielo.algorithms.filters import _broad, _gauss, _mad, _smoothstep, _wave_blur
from cielo.algorithms.transition import _apply_wings, _sky_wings
from cielo.algorithms.noise_structure import _cloud_adjust_plane, _cloud_noise_masks
from cielo.arrays import _luma


def _lin_smooth(x, amount, unit, chroma):
    if not amount:
        return x
    # Noise estimated at each scale, with a coherent-signal test common
    # to cloudy skies and fields with very different exposure depths.
    n=int(np.clip(round(np.log2(unit))+3+int(chroma),2,7))
    detail=np.zeros_like(x)
    for level in range(n):
        low=_wave_blur(x,1<<level)
        band=x-low
        sc=max(.003,_mad(band[::3,::3]))
        sig=sc*((3.45 if chroma else 2.85)*amount**1.18+.12)
        if (1<<level)<1.5*unit:
            sig*=1.33
        filt=np.clip((np.abs(band)/sig-.85)/1.18,0.,1.)
        gain=(1.-amount)**2+(1.-(1.-amount)**2)*_smoothstep(filt)
        if level==0:
            # Fine detail requires adjacent support above noise.
            gain*=1.-amount+amount*_smoothstep(_wave_blur(np.abs(band),1)/sig)
        detail+=band*gain
        x=low
    return detail+x


def _lin_render(a, pm, star, options, unit, dark, grid=None, report=None):
    pm,footprint=pm
    nr=options['denoise_luma']
    nc=options['denoise_chroma']
    st=options['star_reduction']
    strength=options['stretch']
    sat=options['saturation']
    ha=options['halpha_color']
    contrast=options['contrast']
    sharp=options['sharpen']
    # Use a luminance sensitive to the red signal while giving less
    # weight to the noisy blue channel.
    style=options.get('_style','mosaico')
    if not options.get('_mono',False):
        # A display balance for this camera. Never calibrate stellar fluxes with it.
        if style=='galassia':a*=np.array([1.13,1.,.80],dtype='f')
        if style=='riflessione':a*=np.array([1.25,.84,1.08],dtype='f')
    y=.42*a[...,0]+.43*a[...,1]+.15*a[...,2]
    # Smooth the estimated diffuse fill on the scale of the largest
    # stellar wings, including colour, before nonlinear processing.
    if np.max(pm)>100*dark:
        hm=_smoothstep(pm/(800.*dark))
        if style!='riflessione':hm*=(1.-_smoothstep(y/(55.*dark)))
        haze=np.clip(_broad(hm,4.*unit)*1.85,0.,1.)
        den=1.+(np.maximum(0.,y)/((80. if style=='riflessione' else 28.)*dark))**2
        norm=np.maximum(.035,_broad(1./den,5.*unit))
        haze*=(1.-_smoothstep(y/((360. if style=='riflessione' else 65.)*dark)))
        for c in range(3):
            a[...,c]+=haze*(_broad(a[...,c]/den,5.*unit)/norm-a[...,c])
        y=.42*a[...,0]+.43*a[...,1]+.15*a[...,2]
        del haze,hm,norm,den
    base=_lin_smooth(y,nr,unit,False)
    # Keep high-frequency support in bright filaments, and a little
    # texture in faint emissions on a scale matched to the sampling.
    guide=np.maximum(base,0)/dark
    signal=_smoothstep(guide/8.)
    fine_sup=_smoothstep(guide/65.)
    tex=_gauss(y,max(.55,.66*unit))
    base+=(.078+.23*signal+.61*fine_sup)*(tex-base)*nr
    base+=fine_sup*.65*(y-base)*nr
    # Suppress isolated colour/brightness specks; let the detail
    # of high-S/N regions through at native sampling.
    tex2=_gauss(base,max(.68,.37*unit))
    base+=(tex2-base)*nr*(1.-fine_sup)*.80
    # Very faint data can produce isolated, negative wavelet
    # excursions. Bound those against a second, coarser scale.
    coarse=_broad(y,max(1.05,1.08*unit))
    band=base-coarse
    limit=dark*.57+.38*np.maximum(0.,coarse)
    base+=nr*(1.-fine_sup)*(np.clip(band,-limit,limit)-band)
    del tex,tex2,fine_sup,signal,coarse,band,limit
    masks=_cloud_noise_masks(y,options,unit=unit) if max(nr,nc)>0. else None
    base=_cloud_adjust_plane(y,base,nr,masks)
    if grid is not None:
        base=_inverse_detail(base,grid,options['deconv_detail'],True,report,dark)
    r=_lin_smooth(a[...,0]-y,nc,unit,True)
    b=_lin_smooth(a[...,2]-y,nc,unit,True)
    r+=(_gauss(r,max(.68,.51*unit))-r)*nc*.90
    b+=(_gauss(b,max(.68,.51*unit))-b)*nc*.90
    if masks is not None and nc>0.:
        r=_cloud_adjust_plane(a[...,0]-y,r,nc,masks,True)
        b=_cloud_adjust_plane(a[...,2]-y,b,nc,masks,True)
    del masks
    g=-(.42*r+.15*b)/.43
    del y
    b-=.085*np.maximum(0.,b+base)*_smoothstep(guide/3.)*sat
    g+=.032*np.maximum(0.,g+base)*sat
    r+=.06*np.maximum(0.,r+base)*sat
    if style=='galassia':
        for band in [r,g,b]:
            residual=_broad(band,5.*unit)
            band+=.86*(residual-band)*(1.-_smoothstep(guide/9.))
            band*=.45+.55*_smoothstep(guide/6.)
        del residual,band
    del guide
    floor=.070
    faint=.83*max(.0001,dark)*2.**((.57-strength)*2.6)
    # Measure the faint outskirts before the nonlinear toe and the colour
    # taper. Blend them into the diffuse component before screening stars.
    amount=options.get('sky_transition',0.)
    wings=None
    if style!='mosaico' and amount>0.:
        wings=_sky_wings(base,r,b,faint,unit,style,sat,ha)
        if report is not None:
            report.update(transition_model='diffuso multiscala',transition_field=style)
    # Compress highlights continuously, without clipping the raw core.
    z=base/faint
    lum=floor+.935*(1.-np.exp(-np.arcsinh(np.maximum(z-.11,0)/3.7)/5.25))
    lum+=.012*np.tanh(z)
    # A gentle toe reduces the visibility of very weak residuals.
    if style=='mosaico':
        lum=floor+(lum-floor)*(.41+.59*_smoothstep(z/1.55))
    else:
        lum=floor+(lum-floor)*(.23+.77*_smoothstep(z/1.60))
    support=_smoothstep((z-.4)/2.8)
    # A large field can contain nebular outskirts just above the sky.
    # Limit the contribution of bright knots to the local support map.
    # Keep the 2.1.0 reference at its factory value for the three dedicated
    # fields. The slider crossfades the new model in those fields only.
    softness=.98 if style!='mosaico' else amount
    if softness>0.:
        weak=np.clip(z,-1.45,3.8)
        close=_broad(weak,5.5*unit)
        around=_broad(weak,30.*unit)
        distant=_broad(weak,54.*unit)
        # Evidence on two scales keeps a quiet sky at its own level.
        region=.62*_smoothstep((around-.13)/1.16)+.38*_smoothstep((distant-.12)/1.04)
        if style!='mosaico':region=region**1.6
        edge=softness*region*(1.-_smoothstep((z-1.6)/7.8))
        # Soften the toe where there is diffuse support. Use a smooth
        # positive-part function instead of clipping the faintest signal.
        val=z+.27*(close-weak)
        val+=.21+.15*np.minimum(1.,np.maximum(0.,around))
        pos=.5*(val+np.sqrt(val*val+1.04))
        target=floor+.935*(1.-np.exp(-np.arcsinh(pos/3.5)/5.25))+.012*np.tanh(pos)
        lum+=edge*(target-lum)
        support*=1.-edge*.77
        del weak,close,around,distant,region,val,pos,target
    broad=_broad(lum,12.*unit)
    fine=_broad(lum,1.8*unit)
    lum+=support*(.80*contrast*(lum-broad)+1.08*sharp*(lum-fine))
    del support,broad,fine
    # Add local separation inside luminous filaments, where the global
    # curve is flattest. Keep the gain limited around dark lanes.
    high=_smoothstep((z-9.)/34.)
    lum+=high*contrast*.18*np.tanh((lum-_broad(lum,5.5*unit))/.095)
    del high
    lum=np.clip(lum,0.,.968)
    # Colour comes from measured differences, tapered back to neutral
    # where the diffuse component is below the local noise.
    chi=np.maximum(0.,r-g)/faint
    fade=_smoothstep((z+.5)/2.6)
    if softness>0.:
        # Keep small-scale chromatic noise out of the faint transition.
        shade=edge*(1.-_smoothstep(z/3.8))
        for band in (r,g,b):
            c=np.clip(band,-3.*faint,3.*faint)
            band+=.65*shade*(_broad(c,7.*unit)-c)
        fade+=edge*(.5+.5*np.tanh((z-.35)/1.45)-fade)
        del shade,c,band,edge
    gain=(lum-floor*.65)*fade*(.54+sat*.55)/(np.maximum(base,0)+faint*1.0)
    gain/=1+.21*np.maximum(0.,np.log(np.maximum(1,z/8.)))
    red=_smoothstep(chi/3.)*ha
    out=np.stack([r*gain*(1+red*.15),g*gain-red*lum*.046,b*gain-red*lum*.035],axis=2)
    del r,g,b,red,chi,gain,z
    if wings is None:del base
    fac=np.minimum(1.,np.minimum((.989-lum)/np.maximum(.00001,np.max(out,axis=2)),
                  (.69*lum)/np.maximum(.00001,-np.min(out,axis=2))))
    out*=fac[...,None]
    out+=lum[...,None]
    del fac
    if style!='mosaico' and nr>0.:
        # Distinguish isolated excursions from supported faint emission.
        # Smooth colour more than luma and taper the noise gate continuously.
        sky_signal=lum-floor
        neighbourhood=_broad(np.clip(sky_signal,-.006,.075),16.*unit)
        confidence=_smoothstep((neighbourhood-.0025)/.039)
        texture=_smoothstep((sky_signal-.045)/.145)
        uncertain=(1.-texture)*nr
        unsharp=sky_signal-_broad(sky_signal,2.3*unit)
        faint_clean=sky_signal-uncertain*(.89-.50*confidence)*unsharp
        taper=1.-uncertain*.68*(1.-confidence)
        faint_clean*=taper
        # A mild local contrast curve is limited to resolved emission.
        local=_broad(sky_signal,19*unit)
        amp=.10 if style=='riflessione' else .23
        enhance=1.+amp*_smoothstep((local-.022)/.06)
        new_lum=floor+faint_clean*enhance
        new_lum+=contrast*.40*confidence*(faint_clean-local)
        # Keep the brightest parts monotone, including a saturated bulge.
        new_lum=lum+(new_lum-lum)*(1.-_smoothstep((lum-.49)/.42))
        new_lum=np.clip(new_lum,floor*.73,.968)
        for channel in range(3):
            colour=out[...,channel]-lum
            colour+=nc*(1.-texture)*(.87-.31*confidence)*(_broad(colour,4.2*unit)-colour)
            colour*=taper*(1.+(enhance-1.)*(1.-_smoothstep((lum-.49)/.42)))
            out[...,channel]=np.clip(new_lum+colour,np.maximum(.008,.22*new_lum),.988)
        del colour,confidence,faint_clean,new_lum,neighbourhood,uncertain,texture,taper,enhance
        del unsharp,local,sky_signal
    del lum
    if wings is not None:
        _apply_wings(out,base,wings,faint,amount)
        del wings,base
    val=np.maximum(0.,_luma(star))
    val_sm=_gauss(val,max(.45,unit*.33))
    val+=np.clip(1.-val/(20.*faint),0.,1.)*(val_sm-val)*.9
    light=(1.-np.exp(-np.arcsinh(val/(faint*(3.1+st*8.)))/2.5))*(1.-st*.06)
    del val_sm
    rel=np.minimum(1.,val/np.maximum(pm,.03))
    light*=np.power(rel,.32*st)
    light+=st*.29*(1.-light)*_smoothstep(val/(180.*faint))
    light*=np.minimum(1.,footprint*(1.85-.40*st))
    light+=np.minimum(.11,(1-light)*.16)*_smoothstep(val/(260.*faint))*_smoothstep(pm/(6000.*dark))
    light=np.where(val>0,light,0.)
    del rel,pm,footprint
    tint=np.clip(star*np.array([1.15,1.,.92],dtype='f')/(val[...,None]+faint*2.),.25,1.65)
    tint-= _luma(tint)[...,None]
    tint*=np.minimum(1.,val/(faint*10.))[...,None]*(.82-.50*light[...,None])
    # Temper chromatic noise in the stellar wings, especially in
    # blends with competing masks.
    tint[...,1]=np.minimum(tint[...,1],np.maximum(tint[...,0],tint[...,2])+.04)
    if options.get('_mono',False):
        out[...]=_luma(out)[...,None]
        tint.fill(0.)
    out[...,0]+=options.get('sky_warmth',0)*.021*(1.-fade)
    np.clip(out,0.,1.,out=out)
    stellar=light[...,None]*(1+tint)
    if grid is not None and options['deconv_stars']>0.:
        # Roll off only the brightest stellar highlights. Scale the
        # complete RGB triplet together to keep the colour of the core.
        for start in range(0,len(stellar),128):
            v=stellar[start:start+128]
            mx=v.max(axis=2)
            limit=.93+.058*np.tanh(np.maximum(0.,mx-.93)/.058)
            blend=float(_smoothstep(options['deconv_stars']/.22))
            v*=(1.-blend*np.maximum(0.,1.-limit/np.maximum(mx,.00001)))[...,None]
    result=out+(1-out)*np.clip(stellar,0.,1.)
    return result,out
