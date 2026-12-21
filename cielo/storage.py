"""Cartella locale condivisa da diario, sessioni e preset."""

from pathlib import Path


def app_folder():
    """Keep the original archive in place. Never silently copy or move user data."""
    documents = Path.home() / 'Documents'
    current, previous = documents / 'Skycrome', documents / 'DwarfMini'
    # A user may simply put the new script in a directory named Skycrome.
    # An existing archive takes priority over an empty script directory.
    if previous.is_dir() and not previous.is_symlink():
        if not (current / 'diagnostica.log').is_file() and not (current / 'Preset').is_dir():
            return previous
    return current
