"""Inversione locale della PSF sui filamenti delle foto a emissione."""

import math

import numpy as np

from cielo.algorithms.deconvolution import _TunedPSF, _guard_inverse, _inverse_bands, _psf_tiles
from cielo.algorithms.filters import _broad, _mad, _smoothstep, _wave_blur
from cielo.arrays import _luma


def _ridge_observation(rgb):
    """The red channel brings independent evidence in emission. Retain green
    for luminance structure and give the more erratic blue a small weight.
    Use identical weights before and after the wavelet denoiser.
    """
    return .52*rgb[...,0] + .43*rgb[...,1] + .05*rgb[...,2]


def _ridge_inverse(prior, residual, grid, noise, smoothing):
    """Estimate a correction to the denoised image, with the local stellar PSF.

    The low-noise prior has a wider effective blur. Use the actual, unsmoothed
    PSF on the band of observations removed by denoising. The second term has
    stronger regularisation. Neither term is allowed to change the DC level.
    """
    penalty = .051 * float(np.clip((noise/.004)**.65, .82, 3.2))
    if isinstance(grid, _TunedPSF):
        penalty *= grid.penalty
    def solve(plane, observed):
        def step(patch, cov, quality, fy, fx):
            a, b, c = cov
            # The reflected tiles have a guard band on all sides. Keep the
            # two Nyquist lines symmetric for oblique stellar profiles.
            factor = 2.*math.pi**2 * (1. if observed else 1.+.62*smoothing*smoothing)
            H = np.exp(-factor*(a*fx*fx + 2.*b*fx*fy + c*fy*fy))
            H[:,-1] = .5*(H[:,-1]+H[(-np.arange(256))%256,-1])
            H[128] = np.exp(-factor*(a*fx*fx+.25*c))
            reg = penalty*(1.+18.*(fx*fx+fy*fy))
            if observed:
                kernel = .38*H/(H*H + 2.*reg)
            else:
                kernel = .57*H*(1.-H)/(H*H+reg)
            kernel[0,0] = 0.
            if isinstance(grid, _TunedPSF):
                kernel *= _inverse_bands(grid,cov,fy,fx)
            delta = np.fft.irfft2(np.fft.rfft2(patch)*kernel)
            return (quality*delta).astype(np.float32)
        return _psf_tiles(plane,grid,step)
    correction = solve(prior, False)
    if smoothing > 0.:
        correction += solve(residual, True)
    return correction


def _along_ridges(delta, guide, noise):
    """Diffuse the correction along the tangent, avoiding blur across a ridge.

    Components of the structure tensor are measured on the low-noise image.
    A weak or isotropic gradient gives no preferred direction. Do the stencil
    arithmetic by strips to limit temporary storage on mobile.
    """
    dy, dx = np.gradient(_wave_blur(guide,1))
    scale = _broad(dx*dx+dy*dy, 2.6)
    normal = _broad(dx*dx-dy*dy, 2.6)
    cross = _broad(2.*dx*dy, 2.6)
    del dx,dy
    scale += (.29*noise)**2
    normal /= scale
    cross /= scale
    del scale
    # nx² - ny² and 2nx ny describe the normal. In screen coordinates
    # the tangent has the opposite cross term in its second derivative.
    v = delta
    for _ in range(4):
        padded = np.pad(v,1,mode='edge')
        out = np.empty_like(v)
        for start in range(0,len(v),96):
            s = slice(start,start+96)
            n = len(v[s])
            above, here, below = (padded[j:j+n] for j in (start,start+1,start+2))
            vertical = above[:,1:-1] + below[:,1:-1]
            horizontal = here[:,:-2] + here[:,2:]
            mixed = above[:,:-2] + below[:,2:] - above[:,2:] - below[:,:-2]
            out[s] = (.22*v[s] + .195*(vertical + horizontal)
                      + .18*normal[s]*(vertical-horizontal) - .09*cross[s]*mixed)
        v = out
    return .20*delta + .80*v


def _restore_ridges(clean, observed, grid, amount, smoothing, report, reliability):
    """Partial inverse restricted to supported, unsaturated diffuse structure."""
    if grid is None or amount <= 0. or observed is None:
        return clean
    light = _luma(clean)
    local = _broad(light,4.)
    sample = local[::3,::3]
    lo,sky,high = map(float,np.percentile(sample,[5,32,55]))
    quiet = (sample>=lo) & (sample<=high)
    if not quiet.any():
        return clean
    lowpass = _wave_blur(observed,1)
    noise = max(.001, _mad((lowpass-_wave_blur(lowpass,2))[::3,::3][quiet]))
    del lowpass
    red = _broad(clean[...,0]-clean[...,1],5.)
    red -= np.median(red[::3,::3][quiet])
    red_noise = _mad(red[::3,::3][quiet])
    support = _smoothstep((local-sky-noise)/max(7*noise,.048))
    color = _smoothstep((red-1.5*red_noise)/max(6*red_noise,.065))
    color *= _smoothstep((local-sky)/max(.028,noise*5))
    np.maximum(support,color,out=support)
    del red,color
    if reliability is not None:
        support *= reliability
    support *= 1.-_smoothstep((light-.74)/.22)
    prior = _ridge_observation(clean)
    residual = observed-prior
    residual -= _broad(residual,5.)
    cap = max(.035,6.*noise)
    np.clip(residual,-cap,cap,out=residual)
    delta = _ridge_inverse(prior,residual,grid,noise,smoothing)
    del residual
    delta = _along_ridges(delta,prior,noise)
    bound = .008+.135*np.maximum(0.,local-sky)
    bound += .48*(.5*noise+_broad(np.abs(prior-_wave_blur(prior,2)),3.))
    protect = isinstance(grid, _TunedPSF) and (grid.guard or grid.threshold)
    if not protect:
        del prior
    del local
    delta = amount*support*bound*np.tanh(delta/bound)
    del bound
    if protect:
        _guard_inverse(prior,delta,grid,noise)
        del prior
    report.update(restoration='PSF locale e residuo del segnale diffuso',
                  deconv_noise_estimate=round(noise,8),deconv_noise_units='0-1',
                  ridge_support_fraction=round(float((support>.5).mean()),6))
    active = np.abs(delta[::3,::3][support[::3,::3]>.5])
    report['ridge_median_change_dn'] = round(float(np.median(active))*255.,4) if active.size else 0.
    del support
    # Keep a common luminance increment across colours with a small
    # proportional term to preserve the hue of brighter knots.
    out = np.empty_like(clean)
    factor = 1. + .32*np.clip(delta/np.maximum(.002,light),-.22,.25)
    for k in range(3):
        part = out[...,k]
        np.multiply(clean[...,k],factor,out=part)
        part += .68*delta
        np.clip(part,0.,1.,out=part)
    return out
