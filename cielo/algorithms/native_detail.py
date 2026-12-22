"""Guided native-scale TIFF development, independent of IO and user interface.

One field-wide solution fixes the sky, stretch and edits. The fine pyramid
bands are evaluated from the original samples in overlapping strips. Fitting
the sky or the stretch independently per tile would cause visible seams.
"""
import numpy as np
from PIL import Image

from cielo.algorithms.filters import _gauss, _max_filter, _smoothstep, _wave_blur
from cielo.algorithms.noise_control import noise_options


def _native_luma(rgb):
    return rgb[..., 0]*.36 + rgb[..., 1]*.48 + rgb[..., 2]*.16


def _native_sample(plane, size, top, end, cubic=False, blur=False):
    """Align the pixel centres to the area decoder, with a global, unrounded grid."""
    width, height = size
    h = len(plane)
    # Provide all neighbours to the interpolator even at a strip boundary.
    margin = 4 if blur else 2
    start = max(0, top*h//height - margin)
    stop = min(h, (end*h + height - 1)//height + margin)
    region = np.ascontiguousarray(plane[start:stop], dtype='f')
    if blur:
        region = _gauss(region, .68)
    box = (0., (top*h-start*height)/height, float(plane.shape[1]), (end*h-start*height)/height)
    filters = getattr(Image, 'Resampling', Image)
    mode = filters.BICUBIC if cubic else filters.BILINEAR
    return np.asarray(Image.fromarray(region).resize((width,end-top), mode, box=box))


def _embedded_guide(developed, stars, light, factor):
    """Soften only a closed residual ring exposed by the narrower native PSF.

    The diffuse estimate can dip under a bright embedded star. When a
    guide star is replaced by its much tighter detector profile, that dip
    becomes visible. Require a rise and fall in most directions. Leave
    smooth halos, off-centre filaments and broad reflection clouds alone.
    """
    height, width = light.shape
    if min(height,width) < 15:
        return developed
    radius = 7
    yy, xx = np.mgrid[-radius:radius+1,-radius:radius+1]
    near = (xx*xx+yy*yy <= 4)
    # Ignore saturated plateaus and keep a bounded set of compact stars
    # embedded in bright diffuse signal. Work at guide scale, once per export.
    peaks = (light>.20) & (light==_max_filter(light,3))
    peaks[:radius] = peaks[-radius:] = False
    peaks[:,:radius] = peaks[:,-radius:] = False
    peaks &= (light-_wave_blur(light,1))>.02
    rows, cols = np.nonzero(peaks)
    background = _native_luma(developed[rows,cols].astype('f'))*factor-light[rows,cols]
    candidates = np.flatnonzero(background>.12)
    if len(candidates)>1024:
        strengths = light[rows[candidates],cols[candidates]]
        candidates = candidates[np.argsort(-strengths,kind='stable')[:1024]]
    corrected = developed
    for index in candidates:
        y, x = rows[index], cols[index]
        sl = np.s_[y-radius:y+radius+1, x-radius:x+radius+1]
        weights = light[sl]*near
        dx = xx-(xx*weights).sum()/weights.sum()
        dy = yy-(yy*weights).sum()/weights.sum()
        r = np.hypot(dx,dy)
        original = developed[sl].astype('f')*factor
        diffuse = original-stars[sl].astype('f')/255.
        d = _native_luma(diffuse)
        inner = r<1.6
        ring = (r>=2.6)&(r<=4.2)
        outer = (r>=5.2)&(r<=6.5)
        centre = np.median(d[inner])
        rise = np.median(d[ring])-max(centre,np.median(d[outer]))
        if rise <= .012:
            continue
        sectors = np.floor((np.arctan2(dy,dx)/np.pi + 1.)*4.).astype(int)%8
        def means(mask):
            k = sectors[mask]
            return np.bincount(k,weights=d[mask],minlength=8)/np.maximum(1,np.bincount(k,minlength=8))
        if np.count_nonzero(means(ring)>np.maximum(centre,means(outer))+.012)<6:
            continue
        # Correct only the residual. Keep the true native star, its colour,
        # and the low-frequency gradient around it.
        alpha = _smoothstep((6.-r)/2.)*_smoothstep((rise-.012)/.022)
        delta = np.clip(_gauss(diffuse,1.9)-diffuse,-.12,.12)
        if corrected is developed:
            corrected = developed.copy()
        # Blend against earlier corrections in overlapping windows. Both
        # estimates use the original data so the blur cannot accumulate.
        current = corrected[sl].astype('f')*factor
        result = current + alpha[...,None]*(original+delta-current)
        corrected[sl] = np.rint(np.clip(result,0.,1.)/factor)
    return corrected


class NativeDetail:
    """A low-frequency reference and a noise model shared by all strips."""
    halo = 2

    def __init__(self, rgb, developed, stars, size, linear, options, sigma):
        self.rgb, self.display, self.stars = rgb, developed, stars
        self.size, self.linear = size, linear
        self.sigma = max(.5, float(sigma))
        self.factor = 1./(65535. if developed.dtype.itemsize == 2 else 255.)
        self.y = _native_luma(rgb)*65535.
        # Lower envelope around each working cell. Used only to separate the
        # stellar contribution from sky in the native / reference flux ratio.
        self.floor = -_max_filter(-self.y, 2)
        knobs = options.get('advanced') or {}
        self.opacity = knobs.get('diffuse_opacity', 100)*.01
        # Interpolate flux and star brightness through the same positive
        # kernel. Ratios against a single bilinear cell produce square rims
        # at bright star boundaries. Keep the unblurred base independent.
        self.flux = _gauss(self.y - self.floor, .68)
        opacity = knobs.get('stars_opacity', 100)*.01 * min(1.,knobs.get('star_light',100)*.01)
        self.colour = min(1.,knobs.get('color_gain', 100)*.01)
        point = _native_luma(stars.astype('f'))/255.
        self.star_y = _max_filter(point,1)/max(.05,opacity)
        if linear and self.opacity>0 and opacity>0:
            self.display = _embedded_guide(developed,stars,point,self.factor)
        # Measure the falloff of the same guide used in the composition.
        self.wing = _gauss(point,.68)
        self.peak = _max_filter(self.wing,2)
        if opacity < 1:
            # Even a hidden stellar layer must protect the diffuse residual.
            spikes = (self.y - _gauss(self.y, 1.)) / (self.sigma + .025*self.y)
            self.star_y = np.maximum(self.star_y, .04*_max_filter(_smoothstep((spikes-2.)/5.), 1))
        amounts = noise_options(options)
        self.denoise = amounts['denoise_luma']
        self.chroma = amounts['denoise_chroma']
        self.sharp = 1. + .24*options.get('sharpen',0.) + .18*knobs.get('fine_detail',0)*.01
        self.noise_scale = knobs.get('noise_scale',100)*.01

    def strip(self, raw, start, top, end):
        """Raw includes two context rows each side, except at true image edges."""
        take = slice(top-start, end-start)
        size = self.size
        raw_y = _native_luma(raw)*65535.
        native = raw_y[take]
        soft = _wave_blur(raw_y,1)[take]
        predicted = _native_sample(self.y, size, top, end)
        floor = _native_sample(self.floor, size, top, end)
        # Native fine and intermediate residuals have different noise powers.
        # Protect bright, coherent structure and downweight sky grain. Only
        # these bands are local, so no tile statistics enter the image.
        noise = self.sigma*self.noise_scale
        denoise = self.denoise
        residual = native-soft
        coherence = _smoothstep((np.abs(residual)/noise-1.6)/3.2)
        mid = soft-predicted
        support = _smoothstep((np.abs(mid)/noise-.60)/1.8)
        detail = residual*((1.-denoise)**2 + (2.-denoise)*denoise*coherence)
        detail += mid*((1.-denoise)**2 + (2.-denoise)*denoise*support)
        band = predicted-floor
        # Reconstruct the stellar profile at the position of the original PSF.
        # A regularized ratio avoids division by dark sky. No new star is
        # added if its layer was hidden, even if the original was saturated.
        eps = 1.6*noise
        flux = _native_sample(self.flux,size,top,end)
        ratio = (np.maximum(native-floor,0.)+eps)/(flux+eps)
        star_gain = np.clip(ratio,.015,6.)**.84
        star_gain = 1. + (star_gain-1.)*_smoothstep((np.maximum(native-floor,flux))/(6.*noise))
        star_mask = _smoothstep(_native_sample(self.star_y,size,top,end)/.034)
        # The regularized ratio returns to unity in sky noise. Without
        # a taper this adds the full blurred wing back outside the true PSF.
        # Apply the same taper to RGB, protecting the guide core and any
        # resolved secondary source in the native neighbourhood.
        wing = _native_sample(self.wing,size,top,end)
        peak = _native_sample(self.peak,size,top,end)
        core = _smoothstep((wing/np.maximum(peak,1.e-6)-.04)/.76)
        resolved = _smoothstep((soft-floor-3.*noise)/(1.3*flux+3.*noise))
        # When even the smoothed detector signal is tens of sigma above
        # the floor, relax the compression to avoid a dip in broad cores.
        strength = np.maximum(soft-floor,0.)
        broad = _smoothstep((strength-20.*noise)/(80.*noise))
        # Fade the core correction gradually. Applying full strength into
        # the wings can leave a visible disk on a bright nebular background.
        star_gain += .35*broad*(strength/(strength+300.*noise))*(1.-star_gain)
        star_gain *= 1.-.87*(1.-core)*(1.-resolved)*(1.-.75*broad)
        if self.linear:
            # A local logarithmic slope keeps the fine contrast of the bright
            # core from overwhelming faint dust at the foot of the stretch.
            k = 3.2*noise + .17*np.maximum(predicted,0.) + np.maximum(0.,band)
            gain = .14*self.sharp/k
            amount = .18*np.tanh(detail*gain/.18)
        else:
            gain = self.sharp/65535.
            amount = detail*gain
        good = (1.-star_mask)*self.opacity
        lin_detail = amount*good
        chroma_gain = gain*good*(1.-self.chroma*.85)*self.colour
        if self.linear:
            chroma_gain *= .42*_smoothstep(np.maximum(band,0.)/(10.*noise))
        total = np.empty((end-top,size[0],3), np.float32)
        diffuse = np.empty_like(total)
        for c in range(3):
            display = _native_sample(self.display[...,c],size,top,end,cubic=True)*self.factor
            star = self.stars[...,c]
            base = np.clip(display-_native_sample(star,size,top,end,cubic=True)/255.,0.,1.)
            if self.opacity == 0:
                # Quantization of the stellar guide must not leak into a hidden base.
                base.fill(0.)
            point = _native_sample(star,size,top,end,blur=True)/255.
            # Retain colour detail where it has support in the detector data.
            colour = raw[take,:,c]*65535. - native
            colour -= _native_sample(self.rgb[...,c],size,top,end)*65535. - predicted
            colour = np.clip(colour*chroma_gain,-.04,.04)
            correction = lin_detail + colour
            # Guard shadow/highlight clips and layer opacity. Never pull
            # a hidden or completely black layer up through the other one.
            correction = np.clip(correction, -.90*base, np.minimum(1.-base,1.8*base))
            diffuse[...,c] = base+correction
            total[...,c] = diffuse[...,c]+point*star_gain
        np.clip(total,0.,1.,out=total)
        return total, diffuse
