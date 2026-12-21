"""PSF stellare locale e deconvoluzione adattiva."""

import math

import numpy as np

from cielo.algorithms.advanced import ADVANCED_RANGES
from cielo.algorithms.filters import _mad, _max_filter, _smoothstep, _wave_blur
from cielo.arrays import _luma
from cielo.profiles import _option


def _psf_samples(rgb, sources, linear):
    """Fit elliptical Gaussian cores on input samples, before processing.
    Coordinates and covariance are in pixels of the working grid. A fit on
    a stretched photo measures the displayed profile, not the optical PSF.
    """
    h,w=rgb.shape[:2]
    n=10 if linear else 8
    sy,sx=np.mgrid[-n:n+1,-n:n+1].reshape(2,-1)
    r2=sx*sx+sy*sy
    ring=(r2>=(n-2)**2)&(r2<=n*n)
    core=r2<=2
    # log I = c + bx*x + by*y - .5*(Pxx*x*x + 2Pxy*x*y + Pyy*y*y)
    X=np.column_stack((sx*0+1,sx,sy,-.5*sx*sx,-sx*sy,-.5*sy*sy))
    result=[]
    centres=np.rint(np.asarray(sources).reshape(-1,2)).astype(int)
    centres=centres[(centres[:,0]>=n)&(centres[:,0]<w-n)&
                    (centres[:,1]>=n)&(centres[:,1]<h-n)]
    if len(centres)>12000:
        centres=centres[np.linspace(0,len(centres)-1,12000).astype(int)]
    for i in range(0,len(centres),192):
        xy=centres[i:i+192]
        pixels=rgb[xy[:,1,None]+sy,xy[:,0,None]+sx]
        plane=_luma(pixels)
        outer=plane[:,ring]
        bg=np.median(outer,axis=1)
        noise=np.median(abs(outer-bg[:,None]),axis=1)*1.4826
        amp=plane[:,core].max(axis=1)-bg
        # Reject clipped peaks, weak/undersampled cores and obvious blends.
        ok=(pixels[:,core].max(axis=(1,2))<.988)&(amp>np.maximum(5.5*noise,1.e-7 if linear else .060))
        ok&=(np.percentile(outer,90,axis=1)-bg < .43*amp)
        if not ok.any():
            continue
        xy=xy[ok]
        v=(plane[ok]-bg[ok,None])/amp[ok,None]
        inside=(v>.18)&(v<1.02)&(r2<=(n-2)**2)
        # Under-sampled profiles on a reduced stack rarely cover seven
        # useful pixels. Fit two 3-point log parabolas on high-SNR peaks
        # only. No estimate of orientation is attempted from a cross.
        if linear:
            side=v[:,r2==1]
            middle=v[:,r2==0]
            m=(middle[:,0]>.999)&(side.min(axis=1)>.021)&(side.max(axis=1)<.999)
            m&=(side.min(axis=1)*amp[ok]>2.5*noise[ok])
            m&=(np.sum(inside,axis=1)<7)
            ly,lx,hx,hy=np.log(np.maximum(side,.001)).T
            wx=1./np.maximum(.001,-lx-hx)
            wy=1./np.maximum(.001,-ly-hy)
            m&=(np.minimum(wx,wy)>.16)&(np.maximum(wx,wy)<.74)
            m&=(np.maximum(wx,wy)<2.*np.minimum(wx,wy))
            if m.any():
                result.append(np.column_stack((xy,wx,wx*0,wy))[m])
        wt=inside*np.clip(v,.01,1.)**1.5
        a=X.T[None,:,:]*wt[:,None,:]
        y=np.log(np.maximum(v,.03))
        coef=np.linalg.solve(a@X+np.eye(6)*1.e-7,a@y[:,:,None])[...,0]
        rms=np.sqrt(np.sum(wt*(y-coef@X.T)**2,axis=1)/np.maximum(.001,wt.sum(axis=1)))
        _,bx,by,u,b,c=coef.T
        det=u*c-b*b
        inv=1./np.maximum(det,1.e-6)
        dx,dy=(c*bx-b*by)*inv,(u*by-b*bx)*inv
        mean=.5*(u+c)
        spread=np.hypot(.5*(u-c),b)
        good=(inside.sum(axis=1)>=7)&(mean-spread>.053)&(mean+spread<3.6)
        good&=(mean-spread>.28*mean)&(dx**2+dy**2<2.8)&(rms<(.145 if linear else .19))
        if good.any():
            result.append(np.column_stack((xy,c*inv,-b*inv,u*inv))[good])
    if not result:
        return np.empty((0,5))
    p=np.vstack(result)
    width=np.sqrt(.5*(p[:,2]+p[:,4]))
    med=np.median(width)
    mad=np.median(abs(width-med))
    if mad>med*.30:
        return np.empty((0,5))
    return p[abs(width-med)<max(3.2*mad,.18*med)]


def _psf_field(rgb,sources,linear,report,progress):
    progress('Misura locale dei profili stellari…')
    p=_psf_samples(rgb,sources,linear)
    report.update(psf_samples=int(len(p)),psf_domain='lineare' if linear else 'foto sviluppata')
    if len(p)<8:
        report['restoration']='saltata per PSF incerta'
        report['warnings'].append('Deconvoluzione saltata. Stelle isolate affidabili insufficienti.')
        return None
    h,w=rgb.shape[:2]
    # The PSF is estimated near each tile. Robust local shrinkage blends
    # sparse measurements into the field median instead of extrapolating.
    grid=[]
    global_cov=np.median(p[:,2:],axis=0)
    for y0 in range(0,h,192):
        for x0 in range(0,w,192):
            x=min(w-1,x0+96)
            y=min(h-1,y0+96)
            r2=(p[:,0]-x)**2+(p[:,1]-y)**2
            q=min(len(p)-1,14)
            d=np.partition(r2,q)[q]
            radius2=max(118.**2,.52*d)
            weight=np.exp(-r2/(2.*radius2))
            mean=(weight@p[:,2:]+3.*global_cov)/(weight.sum()+3.)
            fidelity=.42+.58*min(1.,float(np.sum(r2<360.**2))/10.)
            grid.append((x0,y0,mean,fidelity))
    sig=np.array([np.sqrt(.5*(m[0]+m[2])) for _,_,m,_ in grid])
    report.update(psf_tiles=len(grid),psf_fwhm_px_p10_med_p90=np.round(2.35482*np.percentile(sig,[10,50,90]),3).tolist(),
                  restoration='PSF ellittica locale' if linear else 'PSF locale apparente su foto sviluppata')
    return grid


_INVERSE_NEUTRAL = {key: ADVANCED_RANGES[key][2] for key in
                    ('psf_scale','regularization','ring_guard','deconv_threshold',
                     'fine_detail','medium_detail','large_detail')}


class _TunedPSF(list):
    """Keep local PSFs and inverse controls together, with no global edit state."""
    def __init__(self, field, settings):
        scale = (settings['psf_scale'] / 100.) ** 2
        # A radius multiplier scales the entire covariance by its square.
        # Preserve ellipticity, orientation and the measured (unscaled) PSF.
        super().__init__((x, y, np.asarray(cov)*scale, confidence)
                         for x,y,cov,confidence in field)
        self.penalty = settings['regularization'] / 100.
        self.guard = settings['ring_guard'] / 100.
        self.threshold = settings['deconv_threshold'] / 100.
        self.bands = tuple(settings[k] / 100. for k in
                           ('fine_detail','medium_detail','large_detail'))


def _tune_inverse(field, options, report):
    if field is None or not options:
        return field
    settings = {k: options.get(k, default) for k,default in _INVERSE_NEUTRAL.items()}
    if settings == _INVERSE_NEUTRAL:
        return field
    tuned = _TunedPSF(field, settings)
    sig = [math.sqrt(.5*(cov[0]+cov[2])) for _,_,cov,_ in tuned]
    report.update(deconv_settings=settings,
                  psf_model_fwhm_px_p10_med_p90=np.round(
                      2.35482*np.percentile(sig,[10,50,90]),3).tolist())
    return tuned


def _inverse_bands(grid, cov, fy, fx):
    """Three smooth, complementary passbands of the *inverse residual*.

    Split the measured spatial frequencies in each tile at two Gaussian
    half-amplitudes, approximately 5 and 17 pixels per cycle for a 3 px
    FWHM. The soft cuts follow the local sampling and never alter DC.
    """
    gains = getattr(grid, 'bands', None)
    if not gains or not any(gains):
        return 1.
    if gains[0] == gains[1] == gains[2]:
        return 1. + gains[0]
    sigma = float(np.clip(.78 * math.sqrt(.5*(cov[0]+cov[2])), .68, 2.4))
    radius = -2.*math.pi**2 * sigma**2 * (fy*fy + fx*fx)
    short = np.exp(radius)
    long = np.exp(radius * 3.25**2)
    return 1. + gains[0]*(1.-short) + gains[1]*(short-long) + gains[2]*long


def _guard_inverse(signal, correction, grid, noise):
    """Reduce low-confidence corrections and constrain edge overshoot in place.

    Noise, signal and the correction all use the same domain (linear ADU,
    normalized linear, or developed). Each strip includes the full 16-row
    support of the filters, so changing strip size cannot introduce seams.
    """
    threshold = getattr(grid, 'threshold', 0.)
    guard = getattr(grid, 'guard', 0.)
    if not threshold and not guard:
        return
    variance = (1.45 * threshold * max(float(noise), 1.e-9))**2
    for row in range(0,len(signal),96):
        start = max(0,row-16)
        patch = signal[start:row+96+16]
        core = slice(row-start,row-start+96)
        change = correction[row:row+96]
        if threshold:
            short = _wave_blur(patch,1)
            medium = _wave_blur(short,2)
            energy = (short-medium)**2
            energy += .08*(medium-_wave_blur(medium,4))**2
            power = _wave_blur(energy,1)[core]
            change *= power / (power+variance)
            del short, medium, energy, power
        if guard:
            # A dark ring primarily overshoots the local minimum. Limit
            # both excursions while allowing some gain at a bright apex.
            down = patch[core] + _max_filter(-patch,2)[core]
            up = _max_filter(patch,2)[core] - patch[core]
            bounded = np.clip(change, -.38*down, .48*up + .08*down)
            change += guard*(bounded-change)
            del down, up, bounded


def _adaptive_setup(rgb,sources,opt,linear,report,progress):
    detail=_option(opt,'deconv_detail',.65)
    point=_option(opt,'deconv_stars',.50)
    on=bool(opt.get('deconvolution',linear))
    report.update(deconvolution=on,deconv_detail=detail,deconv_stars=point,restoration='spenta')
    if not on or max(detail,point)==0:
        return None
    field = _psf_field(rgb,sources,linear,report,progress)
    return _tune_inverse(field, opt.get('advanced',{}), report)


def _psf_tiles(obs,grid,operation):
    """Apply a local inverse on reflected patches, cross-fading adjacent
    results across 32 pixels. Each FFT has at least 16 guard pixels.
    """
    h,w=obs.shape
    out=np.zeros_like(obs)
    axis=np.arange(256)
    fade=_smoothstep((axis-15.5)/32.).astype('f')
    fy=np.fft.fftfreq(256)[:,None]
    fx=np.fft.rfftfreq(256)[None,:]
    def extent(start,length):
        index=axis+start-32
        coord=index%(2*(length-1))
        coord=np.minimum(coord,2*(length-1)-coord)
        lo=max(0,start-16)
        hi=min(length,start+208)
        cut=slice(lo-start+32,hi-start+32)
        weight=np.ones(256,'f')
        if start>0:
            weight*=fade
        if start+192<length:
            weight*=fade[::-1]
        return coord,slice(lo,hi),cut,weight[cut]
    for x,y,cov,quality in grid:
        iy,oy,cy,wy=extent(y,h)
        ix,ox,cx,wx=extent(x,w)
        field=obs[iy[:,None],ix]
        change=operation(field,cov,quality,fy,fx)
        if change is not None:
            out[oy,ox]+=change[cy,cx]*wy[:,None]*wx
    return out


def _inverse_detail(y,grid,amount,linear,report,dark=None,reliability=None):
    """Wiener-regularized partial inverse on denoised luminance.
    Penalise departures from the measured data, not the image itself.
    This leaves DC and unsupported frequencies alone. A smooth signal
    mask limits changes in the sky and near edges of low coverage.
    """
    if grid is None or amount<=0:
        return y
    sample=y[::3,::3]
    lo,sky,high,top=map(float,np.percentile(sample,[8,36,65,99.5]))
    empty=(sample[1:]>=lo)&(sample[1:]<=high)
    noise=_mad((sample[1:]-sample[:-1])[empty])/1.414 if empty.any() else 0.
    if not np.isfinite(noise):
        noise=0.
    # Work in the input's units (normalised values or linear ADU).
    if dark is not None:
        sky=0.
        floor=max(noise,.68*dark)
        threshold,span=1.6*floor,6.8*floor
    else:
        floor=max(noise,.000001 if linear else .003)
        threshold=max(3.2*floor,.024*(top-sky))
        span=max(10.*floor,(.095 if linear else .20)*(top-sky))
    report['deconv_noise_estimate']=round(float(noise),8)
    report['deconv_noise_units']='ADU' if dark is not None else '0-1'
    noisy=bool(report.get('continuum_noise_dn',0)>8.)
    reg=.015 if linear else (.075 if noisy else .038)
    # The wavelet treatment of a well-sampled mosaic has already smoothed
    # low-contrast structures. Approximate its residual footprint, in
    # quadrature, as part of the transfer model, only on that path.
    preblur=0.
    if dark is not None:
        unit=float(np.clip(max(y.shape)/1806.,.60,5.))
        preblur=.58*unit*report.get('denoise_luma',0.)
        report['deconv_smoothing_sigma_px']=round(preblur,3)
        reg+=.008*preblur
    def inverse(v,cov,quality,fy,fx):
        if float(v.max())<=sky+threshold:
            return None
        a,b,c=cov
        # Apply H/(H²+lambda) to the forward model residual (I-H)y.
        # The penalty increases toward Nyquist to avoid grain and ringing.
        q=2.*math.pi**2*((a+preblur**2)*fx*fx+2.*b*fx*fy+(c+preblur**2)*fy*fy)
        H=np.exp(-q)
        H[:,-1]=.5*(H[:,-1]+H[(-np.arange(256))%256,-1])
        H[128]=np.exp(-2.*math.pi**2*((a+preblur**2)*fx*fx+.25*(c+preblur**2)))
        snr=max(0.,float(np.percentile(v[::5,::5],90))-sky)/max(span,1.e-9)
        penalty=reg*(1.+.65/(.35+snr))*(1.+6.*(fx*fx+fy*fy))
        if isinstance(grid, _TunedPSF):
            penalty *= grid.penalty
        transfer=H*(1.-H)/(H*H+penalty)
        if isinstance(grid, _TunedPSF):
            transfer *= _inverse_bands(grid,cov,fy,fx)
        delta=np.fft.irfft2(np.fft.rfft2(v)*transfer)
        # Limit undershoots close to a dark lane or bright nucleus.
        local=np.maximum(0.,v-sky)
        bound=(.31 if linear else .17)*local+floor*.64
        return (quality*bound*np.tanh(delta/bound)).astype('f')
    correction=_psf_tiles(y,grid,inverse)
    guide=_wave_blur(y,1)
    support=_smoothstep((guide-sky-threshold)/span)
    support*=_smoothstep((y-sky-.5*threshold)/max(.001*floor,threshold))
    if preblur>0:
        # Keep weak, uncorrelated samples at their denoised value. Use
        # the local gradient, measured on a coarser scale, as support.
        coarse=_wave_blur(guide,2)
        dx,dy=np.gradient(coarse)
        amplitude=np.hypot(dx,dy)
        mean_amplitude=_wave_blur(amplitude,3)
        consistency=np.hypot(_wave_blur(dx,3),_wave_blur(dy,3))/np.maximum(mean_amplitude,.00001)
        shape=_smoothstep((consistency-.30)/.62)
        knot=np.abs(coarse-_wave_blur(coarse,4))
        shape=np.maximum(shape,_smoothstep(knot/(.19*np.maximum(0.,coarse)+2.*floor)))
        support*=.13+.87*_wave_blur(shape,2)
        correction=.32*correction+.68*_wave_blur(correction,1)
        del dx,dy,shape,knot,amplitude,mean_amplitude,consistency,coarse
    if not linear:
        # A JPEG stack can contain correlated grain or compression blocks
        # on the very scale of the stellar PSF. Keep detail where adjacent
        # gradients agree or a knot also stands out on a broader scale.
        coarse=_wave_blur(guide,2)
        dx,dy=np.gradient(coarse)
        amplitude=np.hypot(dx,dy)
        mean_amplitude=_wave_blur(amplitude,3)
        alignment=np.hypot(_wave_blur(dx,3),_wave_blur(dy,3))
        consistency=alignment/np.maximum(mean_amplitude,.00001)
        gate=_smoothstep((consistency-.44)/.52)
        knot=coarse-_wave_blur(coarse,5)
        strength=max(.011,.026*(top-sky))
        gate=np.maximum(gate,_smoothstep((knot-strength*.55)/strength))
        support*=.19+.81*_wave_blur(gate,2)
        correction=.38*correction+.62*_wave_blur(correction,1)
        if noisy:
            support*=.74
            correction=.53*correction+.47*_wave_blur(correction,2)
        if report.get('emission'):
            support*=_smoothstep((coarse-sky-.027)/.059)
    if reliability is not None:
        support*=reliability
    if dark is None:
        support*=1.-_smoothstep((y-.85)/.145)
    correction*=support
    correction*=amount
    _guard_inverse(y,correction,grid,floor)
    return y+correction


def _inverse_rgb(a,grid,amount,linear,report,reliability):
    if grid is None or amount<=0:
        return a
    y=_luma(a)
    out=_inverse_detail(y,grid,amount,linear,report,reliability=reliability)
    gain=(out-y)/np.maximum(y,1.e-8)
    return a*(1.+np.clip(gain,-.23,.27))[...,None]


def _inverse_stars(stars,grid,amount,linear,taper=None,adu=False):
    """Damped, positive Richardson-Lucy on stellar light only.
    Taper sigma accounts for the footprint of the optional photographic
    reduction mask. Use a single gain for all colours. Multiplicative
    updates cannot light up empty pixels, even near saturated stars.
    """
    if grid is None or amount<=0:
        return stars
    y=np.maximum(_luma(stars),0.)
    axis=(np.arange(256)+128)%256-128
    yy,xx=np.meshgrid(axis,axis,indexing='ij')
    def step(v,cov,quality,fy,fx):
        peak=float(v.max())
        if peak<=1.e-12:
            return None
        a,b,c=cov
        # Precision adds under multiplication of Gaussian profiles.
        det=max(1.e-7,a*c-b*b)
        p,q,r=c/det,-b/det,a/det
        if taper is not None:
            p+=1./taper**2
            r+=1./taper**2
        sigma=math.sqrt(.5*(p+r)/(p*r-q*q))
        # Sample the kernel explicitly to keep it non-negative.
        k=np.exp(-.5*(p*xx*xx+2.*q*xx*yy+r*yy*yy)/(.83**2))
        H=np.fft.rfft2(k/k.sum())
        eps=max(peak*1.e-7,1.e-12)
        estimate=v.astype(np.float64)
        for _ in range(3):
            predicted=np.fft.irfft2(np.fft.rfft2(estimate)*H)
            ratio=(v+eps)/(np.maximum(predicted,0.)+eps)
            update=np.fft.irfft2(np.fft.rfft2(np.clip(ratio,.08,3.))*H.conj())
            if isinstance(grid, _TunedPSF) and grid.penalty != 1.:
                # Relax the multiplicative step around unity. No change
                # at convergence and no illumination of empty pixels.
                update = 1. + (update-1.)*(2./(1.+grid.penalty))
            estimate*=np.clip(update,.45,1.9)
        factor=estimate/np.maximum(v,eps)-1.
        # Temper peak gains separately from the suppression of wings.
        # This is a visual rendering, not photometric reconstruction.
        limit=.52 if linear else .29
        up=limit*np.tanh(np.maximum(factor,0.)/limit)
        if not linear:
            up*=1.-_smoothstep((v-.40)/.55)
        else:
            # Very bright stars on a dark linear stack need little extra
            # core brightness. Scale is 0..1 for FITS and ADU for TIFF.
            up*=1.-.86*_smoothstep((v-(70. if adu else .22))/(240. if adu else .52))
        down=np.maximum(-.96,np.minimum(factor,0.))
        if isinstance(grid, _TunedPSF) and grid.guard:
            # Soften the strongest stellar wing losses, leaving the
            # central brightening and weak adjustments essentially intact.
            down /= 1. - .85*grid.guard*down
        sampling=.46+.54*float(_smoothstep((sigma-.42)/.55))
        return (quality*sampling*(up+down)).astype('f')
    factor=_psf_tiles(y,grid,step)
    factor*=amount
    factor[y<=0]=0.
    for j in range(0,len(y),128):
        stars[j:j+128]*=(1.+factor[j:j+128,:,None])
    return stars
