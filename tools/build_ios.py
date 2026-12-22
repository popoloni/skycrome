"""Package the Skycrome Pythonista distribution from an explicit file list."""
import argparse
import ast
import hashlib
from pathlib import Path
import tempfile
import zipfile

from build import artifact, assemble, ROOT

SESSION = ROOT / 'mobile-app' / 'skymobile' / 'session.py'
VERSION = next(ast.literal_eval(n.value) for n in ast.parse(SESSION.read_bytes()).body
               if isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', '') == 'VERSION')
PREFIX = 'Skycrome_' + VERSION.replace('.', '_')
BETA = '-beta' in VERSION
DOWNLOAD = ROOT / ('experimental' if BETA else 'downloads') / (PREFIX + '_iOS.zip')
# The illustrated guide has its own release cycle.
GUIDE = 'docs/Skycrome_Guide_3_2_0_beta6.pdf'
FILES = ROOT / 'tools' / 'ios-files.txt'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sources(include_pdf=True):
    names = FILES.read_text(encoding='utf-8').splitlines()
    if len(set(names)) != len(names):
        raise ValueError('Duplicate entry in the iOS file list')
    if include_pdf:
        names.append(GUIDE)
    if artifact().read_bytes() != assemble():
        raise ValueError('Run python tools/build.py to update the classic script')
    for name in sorted(names):
        path = ROOT / name
        if not path.resolve().is_relative_to(ROOT) or path.is_symlink() or not path.is_file():
            raise ValueError('Missing or unsafe source ' + name)
        data = path.read_bytes()
        if BETA and name == 'tools/ios/README.md':
            heading = (f'# Skycrome {VERSION} for Pythonista\n\n'
                       'Experimental build. Keep the stable folder. Choose Profile → Auto Adaptive '
                       'to try a suggestion for this image. Every image opens in Auto Classic.\n\n'
                       'Versione sperimentale. Mantieni la cartella stabile. Scegli Profilo → '
                       'Auto Adaptive per provare un suggerimento. Ogni foto si apre in Auto Classic.\n')
            data = heading.encode('utf-8') + data.partition(b'\n')[2]
        if name.endswith('.py'):
            ast.parse(data, filename=name, feature_version=(3, 10))
        yield 'README.md' if name == 'tools/ios/README.md' else name, data


def write(output, include_pdf):
    checksums = []
    with zipfile.ZipFile(output, 'w') as archive:
        def add(name, payload):
            item = zipfile.ZipInfo(PREFIX + '/' + name, (2026, 12, 21, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            archive.writestr(item, payload, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)

        for name, data in sources(include_pdf):
            add(name, data)
            checksums.append(f'{digest(data)}  {name}\n')
        add('SHA256SUMS.txt', ''.join(checksums).encode('utf-8'))


def verify(archive_path, include_pdf):
    with zipfile.ZipFile(archive_path) as archive:
        paths = archive.namelist()
        if len(paths) != len(set(paths)) or archive.testzip() is not None:
            raise ValueError('Duplicate or damaged archive members')
        expected = []
        for name, data in sources(include_pdf):
            if archive.read(PREFIX + '/' + name) != data:
                raise ValueError('Source mismatch in ' + name)
            expected.append(f'{digest(data)}  {name}\n')
        if (len(paths) != len(expected) + 1 or
                archive.read(PREFIX + '/SHA256SUMS.txt') != ''.join(expected).encode('utf-8')):
            raise ValueError('Unexpected files or invalid SHA256SUMS.txt')
    print(f'{len(paths)} files verified in {archive_path.name}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Verify an existing ZIP against the source tree')
    parser.add_argument('--with-manual', action='store_true', help='Include the English guide from docs in the ZIP')
    parser.add_argument('--output', type=Path, help='Override the path in build/ or the ZIP to check')
    args = parser.parse_args()
    default = DOWNLOAD if args.check else ROOT / 'build' / DOWNLOAD.name
    target = args.output or default
    if not args.check:
        if target.suffix.lower() != '.zip':
            parser.error('Choose an output path ending in .zip')
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            draft = Path(tmp) / target.name
            write(draft, args.with_manual)
            verify(draft, args.with_manual)
            draft.replace(target)
    else:
        verify(target, args.with_manual)
    print(digest(target.read_bytes()), target)


if __name__ == '__main__':
    main()
