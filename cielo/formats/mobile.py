"""Adattatori per asset fotografici e decodifica nativa fornita dal chiamante."""

from cielo.formats.reader import load_frame


def load_mobile_frame(path, workdir, decode, max_side=2048):
    """Use iOS when Pillow lacks the WebP or HEIF decoder. Preserve FITS/PNG16/TIFF errors."""
    from pathlib import Path
    path = Path(path)
    try:
        return load_frame(str(path), max_side=max_side)
    except (OSError, SyntaxError) as decode_error:
        with path.open('rb') as f:
            head = f.read(32)
        if head[:4] in (b'II*\x00', b'MM\x00*', b'II+\x00', b'MM\x00+'):
            # No conversion to a preview via UIKit/Photos on decode failure.
            raise ValueError('TIFF illeggibile. Apri da File lo stack originale TIFF a 16 bit '
                             'senza compressione. ' + str(decode_error)) from decode_error
        if head[:4] == b'RIFF' and head[8:12] == b'WEBP':
            kind = 'WebP'
        elif head[4:8] == b'ftyp' and head[8:12] in (b'heic', b'heix', b'mif1', b'hevc'):
            kind = 'HEIF'
        else:
            raise
        try:
            image = decode(path.read_bytes())
            if image is None:
                raise OSError('Decoder iOS non disponibile.')
            width, height = image.size
            if max(width, height) > 24000 or width * height > 70000000:
                raise ValueError('Immagine troppo grande per questo flusso su iPhone.')
            converted = Path(workdir) / 'decodifica_ios.png'
            converted.write_bytes(image.to_png())
            del image
        except (ImportError, OSError, TypeError, AttributeError) as error:
            raise OSError('Impossibile leggere il file {}. Esportalo come PNG '
                          'senza ridimensionarlo. {}'.format(kind, error)) from decode_error
        rgb, info = load_frame(str(converted), max_side=max_side)
        info['source_format'] = kind
        info['warnings'].append('Immagine {} decodificata da iOS come PNG a {} bit.'.format(
            kind, info['bits']))
        return rgb, info


def load_photo_asset(asset, workdir, read_frame, max_side=2048):
    """Read an edited Photos asset, keeping the legacy two-argument reader at 2048."""
    import shutil
    from pathlib import Path
    suffix = '.img'
    try:
        data = asset.get_image_data(original=False)
        if data is None:
            raise OSError('iOS non ha fornito i dati della foto.')
        suffix = {'public.jpeg': '.jpg', 'public.png': '.png',
                  'public.heic': '.heic', 'public.heif': '.heif',
                  'public.tiff': '.tif', 'org.webmproject.webp': '.webp'}.get(
                      getattr(data, 'uti', ''), '.img')
        path = Path(workdir) / ('foto' + suffix)
        with data, path.open('wb') as out:
            data.seek(0)
            shutil.copyfileobj(data, out)
        if max_side == 2048:
            rgb, info = read_frame(path, workdir)
        else:
            rgb, info = read_frame(path, workdir, max_side)
    except OSError as original_error:
        # Alcuni asset di Foto sono leggibili soltanto dal decoder nativo di iOS.
        # Evita di convertire file scientifici ad alta profondità per aggirarne i limiti.
        if suffix not in ('.heic', '.heif', '.webp', '.img'):
            raise
        image = asset.get_image(original=False)
        if image is None:
            raise OSError('Foto non disponibile. Verifica il permesso Foto e che '
                          'l’originale iCloud sia scaricato.') from original_error
        if image.mode not in ('RGB', 'RGBA', 'L'):
            raise ValueError('Il decoder di Foto ha restituito una profondità '
                             'non supportata. Importa il file originale da File.')
        from PIL import ImageOps
        image = ImageOps.exif_transpose(image)
        path = Path(workdir) / 'foto_decodificata.png'
        image.save(str(path), format='PNG', icc_profile=image.info.get('icc_profile'))
        del image
        rgb, info = load_frame(str(path), max_side=max_side)
        info.setdefault('warnings', []).append('Foto è stata decodificata da iOS in una copia PNG.')
    return rgb, info
