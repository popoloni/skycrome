"""The 56-page layout. Drawing helpers use points from the upper left corner."""
from pathlib import Path
import re

from fontTools.ttLib import TTFont as Inspect
from reportlab import rl_config
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics as pm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from content import chapters, pages


ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / 'assets'
W, H = 595, 842
N = 56


def draw(file):
    """Write the full-resolution first pass for lossless PDF assembly."""
    rl_config.useA85 = False
    pdf = Canvas(str(file), pagesize=(W, H), pageCompression=1, invariant=1, pdfVersion=(1, 5), lang='en-GB')
    pdf.setAuthor('Skycrome')
    pdf.setTitle('Skycrome 3.0.1    /    The deep-sky processing guide')
    pdf.setSubject('An illustrated guide to processing astronomical images in Skycrome on iPhone, iPad and desktop')
    pdf.setKeywords('Skycrome, astrophotography, Pythonista, M33, IC 443, NGC 2264, NGC 2174, M42, Horsehead, deconvolution')
    pdf.setCreator('Skycrome • English edition')
    R = 'Inter'
    B = 'Inter-Bold'
    glyph = {}
    for fam, w in [(R, '400Regular'), (B, '700Bold')]:
        path = str(ROOT / 'fonts' / ('Inter_' + w + '.ttf'))
        pm.registerFont(TTFont(fam, path))
        with Inspect(path) as font:
            glyph[fam] = set(font.getBestCmap())
    dark = '#081928'
    teal = '#05675b'
    grey = '#526879'
    body = '#314e62'
    ink = '#0d2539'
    mint = '#61e4c4'
    line = '#cad8dd'
    box = '#def5ed'
    gold = '#ffbf76'
    white = '#ffffff'
    pale = '#c7dce5'

    def bar(x, y, w, h, fill, rad=0):
        pdf.setFillColor(HexColor(fill))
        if rad:
            pdf.roundRect(x, H - y - h, w, h, rad, fill=1, stroke=0)
        else:
            pdf.rect(x, H - y - h, w, h, fill=1, stroke=0)

    def tw(s, font, sz):
        return pm.stringWidth(s, font, sz)

    def text(x, y, s, size=11.15, font=R, color=body, align='l', w=None):
        pdf.setFillColor(HexColor(color))
        pdf.setFont(font, size)
        fn = {'r': pdf.drawRightString, 'l': pdf.drawString, 'c': pdf.drawCentredString}[align]
        if w and tw(s, font, size) > w + 0.02:
            raise ValueError(f'Text too wide on page {pdf.getPageNumber()}: {s}')
        assert all((ord(ch) in glyph[font] for ch in s)), s
        fn(x, H - y, s)

    def wrap(s, w, size=11.15, font=R):
        out = []
        ln = ''
        for t in re.findall('[Pp]ages? \\d+[.,]?|python3 mobile-app/main.py|\\S+', s):
            cand = (ln + ' ' + t).strip()
            if ln and tw(cand, font, size) > w:
                out.append(ln)
                ln = t
            else:
                ln = cand
        if ln:
            out.append(ln)
        # Keep short final words with some context.
        if len(out) > 1 and len(out[-1]) <= 8 and (len(out[-2].split()) >= 3) and (not re.search('[Pp]ages? \\d+[.,]?$', out[-2])):
            left, word = out[-2].rsplit(' ', 1)
            if tw(word + ' ' + out[-1], font, size) <= w:
                out[-1] = word + ' ' + out[-1]
                out[-2] = left
        return out

    def block(x, y, s, w, size=11.15, lead=15.72, font=R, color=body, maxlines=99):
        lines = wrap(s, w, size, font) if isinstance(s, str) else s
        if len(lines) > maxlines:
            raise ValueError(f'Too many lines on page {pdf.getPageNumber()}: {lines}')
        for i, a in enumerate(lines):
            text(x, y + i * lead, a, size, font, color, w=w)
            for m in re.finditer('\\b[Pp]ages? (\\d+)', a):
                xx = x + tw(a[:m.start()], font, size)
                ww = tw(m.group(), font, size)
                bar(xx, y + i * lead + 1.9, ww, 0.45, teal)
                go(int(m.group(1)), xx - 1, y + i * lead - size, ww + 2, size + 3)
        return y + lead * (len(lines) - 1)

    def go(page, x, y, w, h):
        pdf.linkRect('', f'page{page}', (x, H - y - h, x + w, H - y), relative=0, thickness=0)

    def dest(n, title, level=0):
        assert n == pdf.getPageNumber(), (n, pdf.getPageNumber())
        pdf.bookmarkPage(f'page{n}', fit='Fit')
        pdf.addOutlineEntry(title, f'page{n}', level=level, closed=level == 0 and n != 1)

    def hdr(a, b):
        bar(0, 0, W, 5, teal)
        bar(32, 47, 531, 0.6, line)
        text(32, 34, a, 9.2, B, teal)
        text(563, 34, b, 9.2, B, grey, 'r')

    def foot(n, label):
        bar(32, 793, 531, 0.65, line)
        text(32, 815, 'Skycrome   /   3.0.1', 9, B, teal)
        go(1, 28, 798, 116, 32)
        text(172, 815, 'Contents', 9, B, teal)
        go(2, 162, 798, 66, 33)
        text(267, 815, label, 9, R, grey)
        text(563, 815, f'{n:02}   /   {N}', 9, B, ink, 'r')
        if n > 2 and n < 56:
            go(max((k for k in chapters if k <= n)), 258, 798, 194, 33)
        if n < 56:
            go(n + 1, 512, 798, 56, 33)

    def shotpath(name):
        return ASSETS / 'screens' / (name + '.png')

    def pic(path, x, y, w, h, rad=0, rect=None):
        reader = ImageReader(str(path))
        sw, sh = reader.getSize()
        if rect is None:
            rect = (0, 0, sw, sh)
        l, t, r, b = rect
        scale = max(w / (r - l), h / (b - t))
        xx = x + (w - scale * (r - l)) * 0.5 - l * scale
        yy = y + (h - scale * (b - t)) * 0.5 - t * scale
        pdf.saveState()
        cp = pdf.beginPath()
        if rad:
            cp.roundRect(x, H - y - h, w, h, rad)
        else:
            cp.rect(x, H - y - h, w, h)
        pdf.clipPath(cp, stroke=0, fill=0)
        pdf.drawImage(reader, xx, H - yy - scale * sh, sw * scale, sh * scale)
        pdf.restoreState()

    def phone(name):
        bar(286, 160, 277, 536, dark, 12)
        pic(shotpath(name), 287, 161, 275, 275 * 834 / 430, 11)

    def cover():
        dest(1, 'Skycrome 3.0.1')
        bar(0, 0, W, H, dark)
        bar(0, 0, W, 6, mint)
        bar(33, 72, 529, 0.7, '#355063')
        text(33, 50, 'MOBILE EDITION     /     3.0.1', 10.5, B, mint)
        text(562, 50, '21 DEC 2026', 10, B, '#b5cada', 'r')
        text(31, 144, 'Skycrome', 48, B, white)
        text(34, 182, 'The deep-sky processing guide', 24, R, mint)
        text(34, 257, 'DEVELOP A STACK', 10, B, gold)
        block(33, 302, ['How do I bring out', 'faint detail and', 'keep the stars', 'under control?'], 236, 22, 29, B, white)
        block(34, 435, ['Follow five real photographs from', 'the original stack to the final image.', 'Check the sky, refine the stars and', 'keep the settings that worked.'], 236, 12.6, 19, R, pale)
        bar(34, 538, 218, 1, '#36586b')
        for i, (label, page) in enumerate([('Open a stack', 5), ('Read the field', 11), ('Refine the image', 19), ('Try five worked examples', 38)]):
            y = 569 + i * 27
            text(34, y, f'{i + 1:02}', 10, B, mint)
            text(67, y, label, 11, R, white)
            go(page, 34, y - 18, 222, 25)
        bar(33, 687, 147, 39, mint, 8)
        text(48, 712, 'Open contents    →', 12, B, dark)
        go(2, 33, 687, 147, 39)
        bar(298, 224, 266, 514, '#304d61', 15)
        pic(shotpath('m42wide'), 301, 227, 260, 260 * 834 / 430, 12)
        go(46, 299, 225, 264, 512)
        bar(33, 773, 529, 0.7, '#355063')
        text(33, 800, 'Pythonista   /   Local browser', 10.5, B, white)
        text(562, 800, 'Orion mosaic    /    Vespera Passenger', 10.5, R, '#c2d7e2', 'r')
        pdf.showPage()

    def contents():
        dest(2, 'Contents')
        hdr('SKYCROME    /    FIELD GUIDE', 'QUICK NAVIGATION')
        text(31, 86, 'Contents', 29, B, ink)
        text(32, 113, 'Tap a topic or page title. Use Contents at the foot of any page to come back.', 11.3, R, body)
        for x, start, stop in [(32, 3, 32), (306, 32, 56)]:
            y = 146
            for n in range(start, stop):
                if n in chapters:
                    if n != start:
                        y += 12.6
                    name = chapters[n]
                    ix = list(chapters).index(n) + 1
                    text(x, y, f'{ix:02}    {name.upper()}', 10, B, teal)
                    go(n, x, y - 12, 252, 16)
                    y += 18
                title = pages[n - 3][1]
                text(x, y, title, 9.8, R, ink, w=231)
                text(x + 252, y, str(n).zfill(2), 9.2, B, teal, 'r')
                go(n, x, y - 11.4, 253, 15.1)
                y += 15.2
            assert y < 733, 'Contents overflow'
        bar(32, 735, 531, 42, box, 6)
        text(44, 761, 'How the guide was checked    /    Device checklist', 10.2, B, teal)
        text(551, 761, '56', 10.2, B, teal, 'r')
        go(56, 32, 735, 531, 42)
        foot(2, 'Clickable page index')
        pdf.showPage()

    def panel(target):
        bar(286, 160, 277, 536, dark, 12)
        for i in [0, 1]:
            y = 160 + 268 * i
            if i == 0:
                tag = 'INPUT   /   GLOBAL STRETCH' if target == 'M42' else 'INPUT   /   ORIGINAL'
                suffix = 'original'
            else:
                edit = 'MANUAL EDIT' if target == 'NGC2174' else 'EXAMPLE PRESET'
                tag = 'SKYCROME   /   ' + edit
                suffix = 'trial_final' if target == 'NGC2174' else 'preset_final'
            text(300, y + 20, tag, 8.5, B, pale if not i else mint)
            text(550, y + 20, '01' if not i else '02', 8.5, B, pale if not i else mint, 'r')
            pic(ASSETS / 'panels' / f'{target}_{suffix}.png', 293, y + 29, 263, 232, 6)

    def tablet():
        bar(286, 160, 277, 536, dark, 12)
        t = shotpath('tablet')
        text(300, 183, '01     WIDE LAYOUT', 8.8, B, mint)
        pic(t, 293, 194, 263, 219.6, 6)
        text(300, 441, '02     HISTOGRAM AND STATUS', 8.8, B, mint)
        pic(t, 293, 454, 263, 140, 6, (1320, 1319, 2012, 1687))
        block(300, 620, 'The pale peak on the left represents the dark sky. The red channel extends farther into the highlights in this view of the Monkey Head Nebula.', 246, 10.2, 14.4, R, pale, 5)

    def lesson(data):
        n, title, shot, intro, steps, check, tag = data
        section = max((k for k in chapters if k <= n))
        ix = list(chapters).index(section) + 1
        if n == section:
            pdf.bookmarkPage(f's{section}', fit='Fit')
            pdf.addOutlineEntry('%02d   %s' % (ix, chapters[section]), f's{section}', level=0, closed=True)
        dest(n, title, 1)
        hdr(f'{ix:02}    /    {chapters[section].upper()}', 'SKYCROME     •     MOBILE EDITION')
        text(31, 87, title, 26, B, ink, w=533)
        block(32, 116, intro, 531, 11.8, 16.2, R, body, 2)
        if shot.startswith('pair_'):
            panel(shot[5:])
        elif shot == 'tablet':
            tablet()
        else:
            phone(shot)
        y = 179
        for i, (heading, desc) in enumerate(steps):
            if i:
                bar(32, y - 24.1, 234, 0.6, line)
            text(32, y, '%02d' % (i + 1), 10, B, teal)
            text(55, y, heading, 12.25, B, ink, w=211)
            last = block(32, y + 22, desc, 234, 11.15, 15.72)
            y = last + 48.75
        if last > 688:
            raise ValueError(f'Steps are too tall on page {n}')
        bar(32, 709, 531, 68, box, 7)
        text(44, 727, tag, 8.4, B, teal)
        block(44, 744, check, 505, 10.2, 13.3, R, ink, 3)
        foot(n, chapters[section])
        pdf.showPage()

    def checklist():
        dest(56, 'How the guide was checked')
        hdr('VERIFICATION', 'RELEASE 3.0.1')
        text(31, 87, 'How the guide was checked', 26, B, ink)
        block(32, 115, 'The examples use the Skycrome 3.0.1 mobile editor and engine 2.5.0. The checks below distinguish the calculations from the parts that need a physical device.', 531, 11.7, 16.5, R, body, 2)
        rows = [
            (
                'Interface and language',
                'The phone views use a touch-enabled Chromium browser at 430 × 834 CSS pixels. '
                'The English instructions keep the Italian control names. Page 9 shows a wider '
                'layout.',
            ),
            (
                'Source photographs',
                'Five project images cover the Monkey Head, M33, the Cone, the Jellyfish and '
                'the Orion mosaic. Only the Monkey Head photograph comes with the app. The '
                'other four recipes are included.',
            ),
            (
                'Field recognition',
                'The offline solver matched all five fields. Each worked example uses the 2048 '
                'px limit. A different crop, resolution or decoder can change the match and the '
                'suggested settings.',
            ),
            (
                'Before and after',
                'Each pair uses identical framing. A global stretch makes the linear Orion '
                'input visible. The final images come directly from the engine. No external '
                'colour edits were added.',
            ),
            (
                'Layer reconstruction',
                'The five automatic results, four built-in examples and the manual Monkey Head '
                'edit were checked pixel by pixel. Adding the two 8-bit RGB layers reproduced '
                'all ten final images.',
            ),
            (
                'Export and recovery',
                'Tests included the original TIFF, a derived FITS, a preset and a cancelled '
                'picker. The native picker was simulated. The external mapping service received '
                'no data.',
            ),
            (
                'Using this guide',
                'On each page, tap Contents to choose another task or the version label to '
                'return to the cover. The PDF bookmarks follow the same chapters.',
            ),
        ]
        for i, (head, txt) in enumerate(rows):
            y = 164 + i * 59.7
            text(32, y, '%02d' % (i + 1), 10, B, teal)
            text(58, y, head, 12.7, B, ink)
            block(58, y + 18, txt, 505, 10.65, 14.4, R, body, 2)
        bar(32, 577, 531, 199, dark, 11)
        text(49, 603, 'Confirm on your own iPhone or iPad', 14, B, mint)
        tests = [
            'Open a photo, cancel a second selection and verify that the editor still responds. '
            'Check both the system library and the File route on your device.',
            'Change Gamma on the demo, wait for Sviluppo completato, then undo. Compare the '
            'same star at 100% and at fit before exporting.',
            'Send one PNG to Photos and a set of products to Files. Reopen the archive and '
            'confirm that the original stack is still available separately.',
        ]
        for i, desc in enumerate(tests):
            y = 628 + 38 * i
            text(49, y, '•', 10, B, mint)
            block(64, y, desc, 476, 10.6, 14, R, white, 2)
        text(49, 752, 'Physical iOS pickers, permissions and device memory limits require an on-device check.', 9.7, B, gold, w=490)
        foot(56, 'Device checklist')
        pdf.showPage()

    cover()
    contents()
    for data in pages:
        lesson(data)
    checklist()
    pdf.save()
