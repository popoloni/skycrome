"""Keep a private original for one session and stream native TIFF exports."""
from pathlib import Path
import shutil
import struct
import tempfile

import numpy as np

from cielo.algorithms.native_detail import NativeDetail, _native_luma
from cielo.formats.native_rows import TiffRows, write_set
from cielo.formats.png import _read_png16


def native_tiff_size(info):
    size = tuple(info.get('original_size') or ())
    if (info.get('format') == 'TIFF' and info.get('bits') == 16 and len(size)==2
            and size != tuple(info.get('working_size') or size)):
        return size
    return None


def retain_tiff(path, workdir, info):
    """The picker may revoke access. Copy bytes, never a reference to its URL."""
    if not native_tiff_size(info):
        return None
    target = Path(workdir) / 'original.tif'
    try:
        with tempfile.TemporaryDirectory(dir=str(workdir)) as folder:
            copy = Path(folder)/'stack.tif'
            shutil.copyfile(path, copy)
            if copy.stat().st_size != Path(path).stat().st_size:
                raise OSError('TIFF incompleto.')
            copy.replace(target)
    except OSError as exc:
        raise OSError('Impossibile conservare il TIFF originale. Verifica lo spazio libero.') from exc
    return target


def _native_noise(reader):
    """Robust ADU estimate from a few short bands across the original field."""
    _, h = reader.size
    sigmas = []
    for y in np.linspace(0, h-4, 9, dtype=int):
        light = _native_luma(reader.read(int(y), int(y)+4))*65535.
        diff = light[1:]-light[:-1]
        sigmas.append(float(np.median(np.abs(diff-np.median(diff))))*1.04836)
    return max(.5,float(np.median(sigmas)))


def prepare_native_export(path, rgb, info, options, outputs, staging, render, progress):
    """Evaluate native fine scales once for all products; keep solver and views untouched."""
    size = native_tiff_size(info)
    if not size or not path or not Path(path).is_file():
        raise ValueError('TIFF originale non disponibile. Riapri il file.')
    reader = TiffRows(path)
    if reader.size != size or tuple(info['working_size']) != rgb.shape[1::-1]:
        raise ValueError('TIFF originale non disponibile. Riapri il file.')
    w,h = size
    guide = staging / 'sviluppo_16bit.png'
    if guide.is_file():
        with guide.open('rb') as f:
            spec = struct.unpack('>IIBBBBB', f.read(29)[16:29])
        if spec[:4] != (*rgb.shape[1::-1],16,2):
            raise ValueError('Dimensioni PNG incoerenti.')
        developed = _read_png16(guide,spec)
        guide.unlink()
    elif outputs['png16']:
        raise ValueError('PNG 16 bit incompleto.')
    else:
        developed = np.asarray(render[0])
    engine = NativeDetail(rgb,developed,np.asarray(render[2]),size,info['linear'],options,_native_noise(reader))
    targets = {'final':(staging/'native_finale.png',8)}
    if outputs['layers']:
        targets.update(base=(staging/'native_senza_stelle.png',8),stars=(staging/'native_stelle_ridotte.png',8))
    if outputs['png16']:
        targets['deep'] = (guide,16)

    def update(percent):
        progress('Sviluppo TIFF · {} × {} px · {}%'.format(w,h,percent))

    def strips():
        # Bound allocations even for wide mosaics. All profiles use the
        # same absolute coordinates, including the last partial band.
        step = max(1, min(256, 196608//w))
        checkpoint = getattr(progress,'checkpoint',None)
        sent = -1
        for top in range(0,h,step):
            if callable(checkpoint):
                checkpoint()
            pct = (20*top//h)*5
            if pct!=sent:
                update(pct)
                sent = pct
            end = min(top+step,h)
            start = max(0,top-engine.halo)
            block = reader.read(start,min(h,end+engine.halo))
            total, diffuse = engine.strip(block,start,top,end)
            final = np.rint(total*255.).astype('uint8')
            group = {'final':final}
            if 'base' in targets:
                base = np.minimum(final,np.rint(diffuse*255.).astype('uint8'))
                group.update(base=base, stars=final-base)
            if 'deep' in targets:
                group['deep'] = total
            yield group
            del group, total, diffuse, block, final

    write_set(targets,size,strips())
    update(100)
    render[-1].update(native_export=True, export_size=size, detail_method='guided-native-tiff-v2',
                      native_noise_adu=engine.sigma, reference_size=rgb.shape[1::-1])
