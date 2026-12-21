"""Anteprime, PNG di sessione e rapporti JSON."""

from cielo.formats.png import save_png


def save_session_image(image, path):
    """Pubblica solo PNG completi anche se l’utente interrompe la scrittura."""
    part = path.with_name('.in_scrittura_' + path.name)
    try:
        save_png(image, str(part))
        part.replace(path)
    finally:
        if part.exists():
            part.unlink()


def save_report(path, report):
    import json

    def json_value(value):
        if hasattr(value, 'tolist'):
            return value.tolist()
        return str(value)

    try:
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=json_value), encoding='utf-8')
    except (TypeError, OSError, ValueError) as error:
        print('Rapporto locale non disponibile:', error)


def save_preview(image, path):
    """Untagged review copy, matching Pythonista Quick Look."""
    image.save(str(path), format='PNG')


def write_json(path, data):
    """Write strict CLI metadata and propagate filesystem errors to the caller."""
    import json
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')


def preview_bytes(image):
    """Short-lived bytes for Pythonista. No files written on slider changes."""
    import io
    buf = io.BytesIO()
    image.save(buf, format='PNG', compress_level=1)
    return buf.getvalue()
