"""Mappe annotate e confronti prima e dopo, senza interfaccia interattiva."""

import unicodedata

from PIL import Image
from PIL import ImageDraw
from PIL import ImageFont
import numpy as np

from cielo.algorithms.stars import separate_layers
from cielo.algorithms.tone import _linear_partition, _render_linear_layers
from cielo.arrays import _LANCZOS, _luma
from cielo.i18n import tr
from cielo.algorithms.composition import _layer_edits, _mix_working, layer_settings
from cielo.algorithms.finish import finish_settings, finish_lut


def _tiff_reference(rgb,report):
    """Uncorrected preview. Only one global RGB curve, labelled in the UI."""
    v=rgb*(65535./max(.01,report['tiff_sky_level_adu']))
    return np.clip(.40*np.arcsinh(v),0.,1.)


def _nova_font(size):
    # Pillow builds without FreeType raise ImportError, not OSError, from
    # truetype(): in v1.2 that aborted the before/after comparison on iPhone.
    for filename in ("DejaVuSans.ttf", "Arial.ttf",
                     "/System/Library/Fonts/Supplemental/Arial.ttf",
                     "/System/Library/Fonts/Core/Helvetica.ttc"):
        try:
            return ImageFont.truetype(filename, size)
        except Exception:
            pass
    try:
        return ImageFont.load_default()
    except Exception:
        return None


def _nova_label(draw, text, font):
    # Pythonista può includere una versione di Pillow con un font bitmap Latin-1.
    try:
        size = None
        if hasattr(draw, "textbbox"):
            try:
                b = draw.textbbox((0, 0), text, font=font)
                size = (b[2] - b[0], b[3] - min(0, b[1]))
            except UnicodeEncodeError:
                raise
            except Exception:
                size = None   # older Pillow: textbbox only for TrueType fonts
        if size is None and hasattr(draw, "textsize"):
            try:
                size = draw.textsize(text, font=font)
            except UnicodeEncodeError:
                raise
            except Exception:
                size = None
        if size is None:
            size = (6 * len(text), 11)   # Pillow's built-in bitmap font
        return text, max(1, int(size[0])), max(1, int(size[1]))
    except UnicodeEncodeError:
        safe = unicodedata.normalize("NFKD", text).encode("ascii", "replace").decode()
        return _nova_label(draw, safe, font)


def _nova_draw_map(image, info):
    width, height = image.size
    font = _nova_font(max(12, min(30, round(min(width, height) / 85))))
    sample = ImageDraw.Draw(image)
    spacing = _nova_label(sample, "Ascensione retta g", font)[2] + 6
    lines = [
        "Centro: AR %.5f deg    Dec %+.5f deg" % (info["ra_deg"], info["dec_deg"]),
        ('Scala %.3f arcsec/pixel   |   '%info["arcsec_per_pixel"])+(
        'AT-HYG / OpenNGC   |   %d stelle   |   RMS %.2f px'%(info['matches'],info['rms_px'])
        if info.get('catalogue_status')=='local' else 'Astrometry.net, job %d'%info['job_id']),
    ]
    if info["catalogue_status"] == "unavailable":
        lines.append("Coordinate risolte. Catalogo oggetti non disponibile.")
    elif not info["objects"]:
        lines.append("Campo risolto. Nessun oggetto nominato dal catalogo nel campo.")
    # Il margine supplementare mantiene integro il campo anche su ritagli stretti.
    lines = [tr(line) for line in lines]
    canvas_width = max(width, max(_nova_label(sample, line, font)[1] + 18 for line in lines))
    canvas = Image.new("RGB", (canvas_width, height + 8 + len(lines) * spacing), "#15212a")
    canvas.paste(image, (0, 0))
    pen = ImageDraw.Draw(canvas)
    for i, line in enumerate(lines):
        _safe_text(pen, (8, height + 3 + i * spacing), line, font, "#edf7ff")
    markers = sorted(info["objects"], key=lambda o: (o["type"] not in ("ngc", "ic"),
                     not (o["name"].startswith("M") and o["name"][1:].strip().isdigit()),
                     (o["x"] - width / 2) ** 2 + (o["y"] - height / 2) ** 2))
    occupied = []
    radius = max(4, min(12, round(min(width, height) / 150)))
    for obj in markers:
        if len(occupied) >= 32:
            break
        x, y = int(round(obj["x"])), int(round(obj["y"]))
        short_name = obj["name"][:42]
        label, tw, th = _nova_label(pen, short_name, font)
        for left in (x + radius + 3, x - tw - radius - 7):
            for top in (y - th - 3, y + 3):
                rect = (left, top, left + tw + 4, top + th + 3)
                if rect[0] < 0 or rect[1] < 0 or rect[2] >= width or rect[3] >= height:
                    continue
                if any(a < rect[2] and c > left and b < rect[3] and d > top
                       for a, b, c, d in occupied):
                    continue
                pen.ellipse((max(0, x-radius), max(0, y-radius), min(width-1, x+radius),
                             min(height-1, y+radius)), outline="#59e5d9")
                pen.rectangle(rect, fill="#10262f")
                _safe_text(pen, (left+2, top+1), label, font, "#a4fff1")
                occupied.append(rect)
                break
            else:
                continue
            break
    info["labels_drawn"] = len(occupied)
    return canvas


def _safe_text(pen, xy, text, font, fill):
    """Labels are optional: a Pillow build without usable fonts still gets the image."""
    try:
        pen.text(xy, text, fill=fill, font=font)
    except Exception:
        try:
            pen.text(xy, unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode(), fill=fill)
        except Exception:
            pass


def comparison_image(rgb, info, final, report):
    """Two matched fields and two native-resolution central crops for iOS Quick Look."""
    from PIL import ImageDraw
    if report.get('linear_mosaic'):
        before = _tiff_reference(rgb,report)
    elif info.get('linear'):
        params = report.get('display_parameters')
        if params is None or len(params) != 4:
            raise ValueError('Curva di visualizzazione FITS mancante.')
        # Mirror the neutral linear pipeline, including saturated halos.
        # Computing the same float32 sum also avoids rounding differences.
        base, star, _, _, halo, peak = separate_layers(rgb, linear=True, dense=False)
        if halo is not None:
            star = star + halo
        del halo, peak
        base, star = _linear_partition(base, star)
        before, _ = _render_linear_layers(base, star, _luma(base + star), _luma(base), params)
        del base, star
    else:
        before = rgb
    original = Image.fromarray(np.rint(np.clip(before, 0, 1) * 255).astype(np.uint8))
    if original.size != final.size:
        raise ValueError('Il confronto richiede immagini con la stessa geometria.')
    w, h = original.size
    cell = 620
    ratio = min(1., cell / w, 620 / h)
    view_size = (max(1, round(w * ratio)), max(1, round(h * ratio)))
    crop_w, crop_h = min(w, cell), min(h, 220)
    x0, y0 = (w-crop_w)//2, (h-crop_h)//2
    label_h = 44
    gap = 4
    base_y = label_h + view_size[1] + gap
    canvas = Image.new('RGB', (2*cell+gap, base_y+label_h+crop_h), '#132030')
    pen = ImageDraw.Draw(canvas)
    font = _nova_font(21)
    for i, (frame, label) in enumerate(((original, 'Stretch globale' if report.get('linear_mosaic') else 'Originale'), (final, 'Elaborata'))):
        x = i*(cell+gap)
        _safe_text(pen, (x+14, 9), tr(label), font, 'white')
        show = frame.resize(view_size, _LANCZOS) if frame.size != view_size else frame
        canvas.paste(show, (x+(cell-view_size[0])//2, label_h))
        _safe_text(pen, (x+14, base_y+9), tr('Dettaglio centrale 1:1'), font, '#bce0de')
        stamp = frame.crop((x0, y0, x0+crop_w, y0+crop_h))
        canvas.paste(stamp, (x+(cell-crop_w)//2, base_y+label_h))
    return canvas


def finish_views(image):
    """Bounded neutral previews, whole field and centre at native sampling."""
    if not isinstance(image, Image.Image):
        # Quantize in strips *before* resizing, just as on the first opening.
        # This intermediate preview never feeds the published products.
        h, w = image.shape[:2]
        preview = Image.new('RGB',(w,h))
        for row in range(0,h,64):
            block = np.clip(image[row:row+64],0.,1.)
            preview.paste(Image.fromarray(np.rint(block*255).astype('uint8')), (0,row))
        image = preview
    w, h = image.size
    side = min(w, h, 420)
    x, y = (w-side)//2, (h-side)//2
    box = (x, y, x+side, y+side)
    scale = min(1., 620. / max(w, h))
    size = max(1, round(w*scale)), max(1, round(h*scale))
    return image.resize(size, _LANCZOS), image.crop(box)


def finish_plot(image, settings, channel=None):
    """Log histogram on the horizontal input axis of the selected transfer."""
    # For single-channel curves, the input has already passed through levels
    # and the master curve. Show the histogram at that stage.
    neutral = finish_settings()
    prior = dict(settings)
    for k in ('red', 'green', 'blue'):
        prior[k] = neutral[k]
    if channel == 'rgb':
        prior['rgb'] = neutral['rgb']
    if channel:
        before = finish_thumbnail(image, prior)
        only = {channel: settings[channel]}
    else:
        before = image
        only = {k: settings[k] for k in ('black','white','gamma','contrast')}
    pen = {'red':'#ff8681','green':'#88d8a4','blue':'#76b4ff','rgb':'#79e5df',None:'#79e5df'}
    index = {'red':0,'green':1,'blue':2}
    hist = np.array(before.histogram()).reshape((3,256))
    hist = hist[index[channel]] if channel in index else hist.sum(axis=0)
    hist = np.log1p(hist)
    hist /= max(1., hist.max())
    lut = finish_lut(only, 256)[:, index.get(channel, 0)]
    bg = Image.new('RGB',(792,180),'#151f2c')
    draw = ImageDraw.Draw(bg)
    for t in (64,128,192):
        draw.line((12+t*3,8,12+t*3,171),'#293749',2)
        draw.line((12,170-t*160//255,778,170-t*160//255),'#293749',2)
    for i, count in enumerate(hist):
        draw.line((12+3*i,170,12+3*i,170-int(154*count)),'#415670',3)
    draw.line((12,170,777,10),'#98a4b9',2)
    path = [(12+3*i,170-int(160*y)) for i,y in enumerate(lut)]
    draw.line(path, pen[channel], width=4)
    for i in ((32,64,128,192) if channel else (settings['black'],settings['white'])):
        x,y = path[i]
        draw.ellipse((x-7,y-7,x+7,y+7),fill=pen[channel],outline='#ffffff',width=2)
    return bg


def finish_thumbnail(image, settings):
    lut = np.rint(255*finish_lut(settings, size=256)).astype('uint8')
    return image.point(lut.T.ravel().tolist())


def layer_preview(views, index, size, sources, options, layer=None):
    """Render a bounded preview from a neutral pair, never from a previous edit.

    The centre is sampled at 1:1, the whole field is already downsampled.
    Return the selected layer *before* its individual curve, or the composite
    *after* all the curves. No preview pixels go back into the processing path.
    """
    base, points = (np.array(pair[index],dtype=np.float32)/255. for pair in views)
    h,w = base.shape[:2]
    settings = layer_settings(options)
    xy = ()
    if len(sources) and settings.get('advanced',{}).get('spike_strength'):
        xy = np.array(sources,dtype=np.float32,copy=True)
        if index:
            xy -= ((size[0]-w)//2, (size[1]-h)//2)
        else:
            xy = (xy+.5)*np.array([w/size[0],h/size[1]],dtype='f')-.5
    if layer in ('diffuse_finish','stars_finish'):
        edits = _layer_edits(base,points,xy,settings.get('advanced',{}),{})
        display = edits[int(layer=='stars_finish')]
    elif layer is None:
        display,_ = _mix_working(base,points,xy,settings,{},preview=True)
    else:
        raise ValueError('Livello di anteprima non riconosciuto.')
    thumb = Image.fromarray(np.rint(np.clip(display,0.,1.)*255.).astype('uint8'))
    if layer is None and options.get('finish'):
        return finish_thumbnail(thumb,finish_settings(options['finish']))
    return thumb
