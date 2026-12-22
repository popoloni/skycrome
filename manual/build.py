"""Skycrome field guides. Build both illustrated guides offline from the project root."""
from pathlib import Path
import argparse, math, json, re, io, os
from tempfile import TemporaryDirectory
from fontTools.ttLib import TTFont as Inspect
from reportlab import rl_config
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics as pm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from PIL import Image
ROOT=Path(__file__).parent.resolve()

W,H=595,842
OUT = ROOT.parent / 'build'
VERSION = '3_2_0_beta6'
N = 74
def load(name):
    return json.loads(Path(name+'.json').read_text(encoding='utf-8'))
def read(lang):
    pages={}
    for name in ('lessons','adjust','worked'):
        for entry in re.split(r'\n\s*\n',Path(name+'.txt').read_text().strip()):
            header,*fields=entry.strip().splitlines()
            no,k=header.strip().split()
            assert len(fields)==10 and all(a.count('|')==1 for a in fields),header
            t,i,h1,d1,h2,d2,h3,d3,tag,tip=[f.split('|')[lang=='it'].strip() for f in fields]
            k={'profile':'b_classic','mode':'b_mode','language':'b_language','diagnosis':'b_diagnosis','tablet':'b_tablet'}.get(k,k)
            d3=d3.replace('choose Use recommended profile','choose Auto Classic').replace('scegli Usa suggerimento automatico','scegli Auto Classic')
            assert int(no) not in pages
            pages[int(no)]=[t,k,i,[(h1,d1),(h2,d2),(h3,d3)],tip,tag]
    assert set(pages)==set(range(3,56))
    pages.update({68+n:d for n,d in enumerate(load('beta')[lang])})
    return pages

def draw(lang, file, full=False):
    it=lang=='it'
    def L(en,italiano): return italiano if it else en
    v='3.2.0'
    version=v+' · beta 6'
    pages=read(lang)
    chapters={3:L('First steps','Primi passi'),11:L('Reading the field','Lettura del campo'),16:L('Inspecting the image','Esame della foto'),19:L('Light and colour','Luce e colore'),27:L('Stars and noise','Stelle e rumore'),32:L('Detail and curves','Dettagli e curve'),38:L('Five worked examples','Cinque esempi guidati'),48:L('Save and export','Salvataggio ed esportazione'),53:L('Checks and recovery','Verifiche e ripristino'),56:L('Practical exercises','Esercitazioni'),57:L('The local catalogue','Il catalogo locale'),60:L('Tones and curves','Toni e curve'),63:L('Fine detail','Dettagli fini'),65:L('Stars and gas','Stelle e nebulosità')}
    chapters[68]=L('Adaptive processing','Sviluppo adattivo')
    contents_name=L('Contents','Indice')
    rl_config.useA85=False
    pdf=Canvas(str(file),pagesize=(W,H),pageCompression=1,invariant=1,pdfVersion=(1,5),lang=L('en-GB','it-IT'))
    pdf.setAuthor('Skycrome')
    pdf.setTitle('Skycrome '+version+'  /  '+L('The deep-sky processing guide','Guida allo sviluppo del cielo profondo'))
    pdf.setCreator('Skycrome  /  '+L('English edition','Edizione italiana'))
    pdf.setSubject(L('An illustrated guide to processing astronomical images on iPhone, iPad and desktop','Guida illustrata allo sviluppo di fotografie astronomiche su iPhone, iPad e computer'))
    pdf.setKeywords('Skycrome, Pythonista, M33, IC 443, NGC 2264, NGC 2174, M42, RGB, PSF')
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
        for t in re.findall('(?:[Pp]ages?|[Pp]agin[ae]) \\d+[.,]?|python3 mobile-app/main.py|\\S+', s):
            cand = (ln + ' ' + t).strip()
            if ln and tw(cand, font, size) > w:
                out.append(ln)
                ln = t
            else:
                ln = cand
        if ln:
            out.append(ln)
        # Keep short final words with some context.
        if len(out) > 1 and len(out[-1]) <= 8 and (len(out[-2].split()) >= 3) and (not re.search('(?:[Pp]ages?|[Pp]agin[ae]) \\d+[.,]?$', out[-2])):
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
            for m in re.finditer('\\b(?:[Pp]ages?|[Pp]agin[ae]) (\\d+)', a):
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

    def section(n):return max(k for k in chapters if k<=n)
    def foot(n,label=None):
        bar(32,793,531,.65,line)
        text(32,815,'Skycrome   /   '+version,8.6,B,teal)
        go(1,28,798,130,32)
        text(174,815,contents_name,9,B,teal)
        go(2,164,798,71,32)
        if n>2:
            text(260,815,label or chapters[section(n)],9,R,grey,w=176)
            go(56 if n>=56 and (n<68 or n==N) else section(n),250,798,182,32)
        text(563,815,f'{n:02}   /   {N}',9,B,ink,'r')
        if n<N:go(n+1,506,798,62,32)
        if n>2:
            text(469,815,'←',11,B,teal)
            go(n-1,452,798,46,32)
        pdf.showPage()
    def fit(s,font,size,w):
        return min(size,w*size/max(tw(s,font,size),1))
    def url(s,x,y,w,h):
        pdf.linkURL(s,(x,H-y-h,x+w,H-y),relative=0,thickness=0)
    def begin(n,title,intro):
        a=section(n)
        ix=list(chapters).index(a)+1
        if a==n:
            pdf.bookmarkPage('c'+str(n),fit='Fit')
            pdf.addOutlineEntry(f'{ix:02}   '+chapters[a],'c'+str(n),level=0,closed=True)
        dest(n,title,1)
        hdr(f'{ix:02}    /    '+chapters[a].upper(),'SKYCROME     /     '+version.upper())
        text(31,87,title,fit(title,B,25.7,532),B,ink,w=533)
        smallblock(32,115,intro,531,11.75,16.1,2)
    def smallblock(x,y,s,w,size,lead,mx,font=R,color=body):
        start=size
        while len(wrap(s,w,size,font))>mx:
            size-=.15
            if size<start-1.6:raise ValueError((pdf.getPageNumber(),s))
        return block(x,y,s,w,size,lead,font,color,mx)
    def tip(tag,desc):
        bar(32,708,531,69,box,7)
        text(44,727,tag.upper(),8.7,B,teal,w=507)
        smallblock(44,744,desc,505,10.45,13.4,3,R,ink)
    def path(name):
        return Path('assets/screens')/lang/(name+'.png')
    used=set()
    readers={}
    def pic(p,x,y,w,h,rad=0,rect=None):
        if not isinstance(p,Path):p=path(p)
        used.add(str(p))
        # Keep close-ups lossless. Omit pixels outside their clipping windows.
        crop=rect if not full and 'labs' in p.parts else None
        key=(p,crop)
        if key not in readers:
            with Image.open(p) as im:
                b=io.BytesIO()
                if crop:
                    im.crop(crop).convert('RGB').save(b,'PNG')
                elif full and 'labs' in p.parts:
                    im.convert('RGB').save(b,'PNG')
                else:
                    im.convert('RGB').save(b,'JPEG',quality=95 if full else 86,subsampling=0,optimize=True)
                b.seek(0)
                readers[key]=ImageReader(b)
        reader=readers[key]
        sw, sh = reader.getSize()
        if rect is None or crop:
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
    def cover():
        dest(1,'Skycrome '+version)
        bar(0,0,W,H,dark)
        bar(0,0,W,6,mint)
        bar(33,72,529,.7,'#355063')
        text(33,50,L('FIELD GUIDE','GUIDA PRATICA')+'     /     '+version.upper(),10.5,B,mint)
        text(562,50,L('ENGLISH','ITALIANO')+'     /     '+L('22 DEC 2026','22 DIC 2026'),10,B,pale,'r')
        text(31,144,'Skycrome',48,B,white)
        text(34,182,L('The deep-sky processing guide','Guida allo sviluppo del cielo profondo'),24,R,mint)
        text(34,253,L('FROM STACK TO FINAL IMAGE','DALLA RIPRESA ALLA FOTO'),10,B,gold)
        block(33,296,L(['Reveal faint gas,','keep the stars','and protect the','dark sky.'],['Rivela i veli di gas,','conserva le stelle','e proteggi il buio','del cielo.']),245,22,29,B,white)
        block(34,427,L('Five photographs, from the spiral arms of M33 to the Horsehead. Try the same settings, inspect the result and learn when to stop.','Cinque fotografie, dai bracci di M33 alla Testa di Cavallo. Prova le regolazioni, osserva il risultato e impara quando fermarti.'),234,12.4,18,R,pale,6)
        bar(34,525,218,1,'#36586b')
        for j,(label,n) in enumerate([(L('Make your first edit','La prima regolazione'),4),(chapters[38],38),(chapters[57],57),(L('Try the exercises','Prova le esercitazioni'),56),(chapters[68],68)]):
            y=551+j*24
            text(34,y,str(n).zfill(2),10,B,mint)
            text(66,y,label,11,R,white)
            go(n,34,y-16,225,22)
        bar(33,687,150,39,mint,8)
        text(49,712,L('Open contents','Apri l’indice')+'    →',12,B,dark)
        go(2,33,687,150,39)
        bar(298,224,266,514,'#304d61',15)
        pic('m42wide',301,227,260,260*834/430,12)
        go(46,299,225,264,512)
        bar(33,773,529,.7,'#355063')
        text(33,800,L('Pythonista   /   Local browser','Pythonista   /   Browser locale'),10.5,B,white)
        text(562,800,L('Orion mosaic','Mosaico di Orione')+'    /    Vespera Passenger',10.5,R,pale,'r')
        pdf.showPage()
    def contents():
        dest(2,contents_name)
        hdr('SKYCROME   /   '+version.upper(),L('QUICK NAVIGATION','NAVIGAZIONE RAPIDA'))
        text(31,84,contents_name,29,B,ink)
        text(32,110,L('Tap a title to open a lesson. Use Contents at the foot of any page to return.','Tocca un titolo per aprire la lezione. Per tornare qui tocca Indice a fondo pagina.'),11.4,R,body)
        for x,start,stop in [(32,3,32),(306,32,56)]:
            y=142
            for n in range(start,stop):
                if n in chapters:
                    if n!=start:y+=10
                    text(x,y,f'{list(chapters).index(n)+1:02}    '+chapters[n].upper(),9.7,B,teal,w=252)
                    go(n,x,y-12,252,16)
                    y+=17
                title=pages[n][0]
                text(x,y,title,fit(title,R,9.65,233),R,ink,w=234)
                text(x+252,y,str(n).zfill(2),9.2,B,teal,'r')
                go(n,x,y-11,253,14.4)
                y+=14.65
            assert y<704,y
        extra=[(56,L('Practical exercises','Esercitazioni')),(57,L('Using the catalogue and finding a field','Uso del catalogo e indice dei campi'))]
        extra.append((68,L('What changes in 3.2.0 beta 6','Novità della 3.2.0 beta 6')))
        extra.append((N,L('Files, checks and further reading','File, verifiche e riferimenti')))
        for j,(n,title) in enumerate(extra):
            y=691+23*j
            bar(32,y,531,21,box if j==0 else '#edf3f7',4)
            text(43,y+15,title,10.2,B,teal)
            text(550,y+15,str(n)+'  →',9.7,B,teal,'r')
            go(n,32,y,531,21)
        foot(2)
    def lesson(n):
        title,key,intro,steps,desc,tag=pages[n]
        begin(n,title,intro.replace('{version}',version))
        bar(286,160,277,536,dark,12)
        if key.startswith('pair_'):
            t=key[5:]
            for i in [0,1]:
                y=160+268*i
                if not i:
                    label=L('INPUT   /   GLOBAL STRETCH','INGRESSO   /   STIRAMENTO GLOBALE') if t=='M42' else L('INPUT   /   ORIGINAL','INGRESSO   /   ORIGINALE')
                    suffix='original'
                else:
                    label='SKYCROME   /   '+(L('MANUAL EDIT','SVILUPPO MANUALE') if t=='NGC2174' else L('EXAMPLE PRESET','ESEMPIO DI REGOLAZIONE'))
                    suffix='trial_final' if t=='NGC2174' else 'preset_final'
                text(300,y+20,label,8.45,B,pale if not i else mint)
                text(550,y+20,'0'+str(i+1),8.5,B,pale if not i else mint,'r')
                pic(Path('assets/panels')/f'{t}_{suffix}.png',293,y+29,263,232,6)
        elif key.endswith('tablet'):
            text(300,183,'01     '+L('WIDE LAYOUT','VISTA ORIZZONTALE'),8.8,B,mint)
            pic(key,293,194,263,219.6,6)
            text(300,441,'02     '+L('HISTOGRAM AND STATUS','ISTOGRAMMA E STATO'),8.8,B,mint)
            pic(key,293,454,263,140,6,(1320,1319,2012,1687))
            block(300,620,L('The sky fills the peak on the left. The longer red shoulder comes from the bright gas in the Monkey Head Nebula.','Il picco a sinistra contiene il cielo. La coda rossa più estesa proviene dal gas luminoso della nebulosa Testa di Scimmia.'),246,10.4,14.4,R,pale,5)
        else:
            pic(key,287,161,275,275*834/430,11)
        y=179
        sz=11.45
        steps=[(h,s.replace('{version}',version)) for h,s in steps]
        while True:
            lead=sz*1.41
            lengths=[len(wrap(s,234,sz)) for _,s in steps]
            room=(685-y-66-(sum(lengths)-3)*lead)/2
            if room>=43:break
            sz-=.1
            assert sz>9.9,(n,steps)
        spacing=min(room,67)
        for j,(heading,desc1) in enumerate(steps):
            if j:bar(32,y-spacing*.5,234,.6,line)
            text(32,y,f'{j+1:02}',10,B,teal)
            text(55,y,heading,fit(heading,B,12.25,211),B,ink,w=211.5)
            y=block(32,y+22,desc1,234,sz,lead)+spacing
        assert y-spacing<689,(n,y,spacing)
        tip(tag,desc)
        foot(n)
    def row(y,heading,desc,x=32,w=531,h=3):
        text(x,y,heading,fit(heading,B,12.6,w),B,ink,w=w+.3)
        smallblock(x,y+20,desc,w,11.1,15.2,h)
    def practice():
        begin(56,L('Choose a practical exercise','Scegli un’esercitazione'),L('Tap a row to jump to a test. Keep the same zoom and change one variable at a time. Use Undo to check whether the last adjustment actually helped.','Tocca una riga per passare alla prova. Mantieni lo stesso ingrandimento e modifica un valore per volta. Con Annulla puoi verificare se la modifica è utile.'))
        labnames=[
        L('Locate the Horsehead on an Orion map','Trova la Testa di Cavallo sulla mappa di Orione'),
        L('Look up a Messier field','Cerca un campo di Messier'),
        L('Look up an NGC, IC or Barnard field','Cerca un campo NGC, IC o Barnard'),
        L('Read an RGB histogram and catch clipping','Leggi un istogramma RGB e riconosci il taglio dei toni'),
        L('Compare four curves on the same nebula','Confronta quattro curve sulla stessa nebulosa'),
        L('Choose between levels and a curve','Scegli tra livelli e curva'),
        L('Set the blur estimate and protect fine detail','Regola la PSF e proteggi le trame fini'),
        L('Recognise excessive deconvolution on M33','Riconosci una deconvoluzione eccessiva su M33'),
        L('Reduce a star field without losing companions','Riduci il campo stellare senza perdere le compagne'),
        L('Bring back the faint edge of a cloud','Recupera il bordo debole di una nube'),
        L('Compare a star with and without artificial spikes','Confronta una stella con e senza raggi artificiali')]
        for c,(start,items) in enumerate([(57,labnames),(68,[pages[n][0] for n in range(68,74)])]):
            y=167 if not c else 492
            text(32,y,L('IMAGE AND MAP','IMMAGINE E MAPPA') if not c else ('SKYCROME 3.2.0    /    BETA 6'),10,B,teal)
            for i,label in enumerate(items):
                n=start+i
                yy=y+10+26*i
                if i%2==0:bar(32,yy,531,25,'#eff5f7',4)
                text(44,yy+17,str(n),10,B,teal)
                text(79,yy+17,label,11.3,R,ink,w=441)
                text(548,yy+17,'→',12,B,teal,'r')
                go(n,32,yy,531,25)
        tip(L('Before you begin','Prima di iniziare'),L('Start with the five worked examples on page 38. The last page links to the original practice files. Restore the starting settings before each test.','Parti dai cinque esempi a pagina 38. Nell’ultima pagina trovi il collegamento ai file per le prove. Ripristina i valori di partenza prima di ogni prova.'))
        foot(56)
    def maps():
        begin(57,L('One field, several objects','Un campo, molti oggetti'),L('Open the Orion TIFF from page 46. Let the automatic match finish. Select Map, expand the viewer, zoom in and pan from the Orion Nebula to the Horsehead.','Apri il TIFF di Orione di pagina 46. Attendi il riconoscimento automatico. Seleziona Mappa, allarga la vista, ingrandisci e scorri dalla nebulosa di Orione alla Testa di Cavallo.'))
        for x,key,t in [(32,'map_orion_full','M42   /   M43'),(304,'map_horse_full','B33   /   IC 434')]:
            bar(x,154,259,323,dark,8)
            text(x+12,174,t,9.3,B,mint)
            text(x+247,174,'141%',9,B,pale,'r')
            pic(key,x+5,183,249,289,5,(30,306,830,1234) if x==32 else (30,440,830,1368))
        row(503,L('Why the name stays M42','Perché rimane il nome M42'),L('The app picks a main target using position and apparent size. The name describes the field. Panning leaves the solution unchanged. Find M43 next to M42 in the left view.','L’app sceglie un soggetto principale considerando posizione e dimensione apparente. Il nome indica il campo e rimane fisso durante lo spostamento. Cerca M43 vicino a M42 a sinistra.'),h=3)
        row(600,L('Read the circles, then inspect the photo','Leggi i cerchi, poi guarda la foto'),L('On the right, B33 marks the dark Horsehead against IC 434. Move down towards Alnitak and then right to the Flame, NGC 2024. Return to Final to check the silhouette without labels.','A destra B33 indica la Testa di Cavallo scura davanti a IC 434. Scendi verso Alnitak e poi spostati a destra fino alla Fiamma, NGC 2024. Torna a Finale per esaminare la sagoma senza etichette.'),h=4)
        tip(L('If Map is unavailable','Se Mappa è disattivata'),L('Open the uncropped stack at 2048 px. Keep stars intact. There is no search box to force a target. If the match still fails, choose the profile yourself or try the optional online export on page 53.','Apri la somma intera a 2048 px, con le stelle intatte. Non esiste un campo di ricerca per forzare il nome. Se manca ancora la soluzione, scegli il profilo a mano o prova la mappa in rete a pagina 53.'))
        foot(57)
    def cat(n):
        cat=load('labs/catalog')
        keys=sorted([k for k in cat if k.startswith('M')==(n==58)],key=lambda k:(re.sub('[0-9]','',k),int(re.search('[0-9]+',k).group())))
        assert len(keys)==(110 if n==58 else 89)
        intro=L('Search this PDF for an identifier such as M33. These 110 reference fields are built in. Skycrome checks them automatically when opening a photo.','Cerca nel PDF una sigla come M33. Questi 110 campi di riferimento sono inclusi. Skycrome li controlla automaticamente quando apri una foto.') if n==58 else L('Another 89 fields complete the local set. A label such as NGC1981 may appear in a solved field even if the object has no separate reference field here.','Altri 89 campi completano il catalogo locale. Un nome come NGC1981 può comparire nella mappa anche se qui manca un campo di riferimento dedicato.')
        begin(n,L('Messier fields','Campi di Messier') if n==58 else L('Barnard, IC and NGC fields','Campi Barnard, IC e NGC'),intro)
        text(32,163,L('CENTRE COORDINATES    /    RIGHT ASCENSION AND DECLINATION IN DEGREES','COORDINATE DEL CENTRO    /    ASCENSIONE RETTA E DECLINAZIONE IN GRADI'),9.6,B,teal)
        num=22 if n==58 else 18
        for c in range(5):
            x=32+107*c
            bar(x,178,103,19,dark,3)
            text(x+4,191,L('Field','Campo'),8.3,B,mint)
            text(x+68,191,L('RA','AR'),8.3,B,pale,'r')
            text(x+98,191,'Dec',8.3,B,pale,'r')
            for j,k in enumerate(keys[c*num:(c+1)*num]):
                y=199+20.4*j
                if j%2==0:bar(x,y,103,20,'#eef4f7')
                ra,dec,_=cat[k]
                def fmt(f):return f.replace('.',',') if it else f
                text(x+3,y+13,k,fit(k,B,8.52,40.5),B,ink,w=41)
                text(x+69,y+13,fmt(f'{ra:.1f}'),8.12,R,body,'r')
                text(x+100,y+13,fmt(f'{dec:+.1f}'),8.12,R,body,'r')
        if n==59:
            row(597,L('What a reference field means','Cos’è un campo di riferimento'),L('A field is a patch of sky used for matching star patterns. Labels mark projected catalogue centres. The exported overlay can draw up to 32 labels and skips overlaps. A missing label does not rule out an object.','Un campo è una zona di cielo usata per riconoscere la geometria stellare. Le etichette indicano centri di catalogo proiettati. La mappa esportata mostra fino a 32 nomi ed evita sovrapposizioni. Un oggetto può restare senza nome.'),h=4)
        else:
            text(32,675,L('Example    /    M42  ·  83.8°  ·  −5.4°      The centre of your image can be elsewhere.','Esempio    /    M42  ·  83,8°  ·  −5,4°      Il centro della foto può trovarsi altrove.'),10.45,B,teal)
        tip(L('Catalogue sources    /    CC BY-SA 4.0','Fonti del catalogo    /    CC BY-SA 4.0'),L('Skycrome uses AT-HYG 3.2 by David Nash / Astronexus and OpenNGC by Mattia Verga. This index rounds the bundled coordinates to 0.1°. Use the links on the last page for credits and licence.','Skycrome usa AT-HYG 3.2 di David Nash / Astronexus e OpenNGC di Mattia Verga. L’indice arrotonda le coordinate incluse a 0,1°. Fonti e licenza sono collegate nell’ultima pagina.'))
        foot(n)
    def img(k):return Path('labs')/(k+'.png')
    def decimal(s):return str(s).replace('.',',') if it else str(s)
    def plot(x,y,w,h,values,col,weight=1):
        p=pdf.beginPath()
        for i,vv in enumerate(values):
            fn=p.lineTo if i else p.moveTo
            fn(x+i*w/(len(values)-1),H-(y+h-vv*h))
        pdf.setStrokeColor(HexColor(col))
        pdf.setLineWidth(weight)
        pdf.drawPath(p,stroke=1,fill=0)
    def grid(x,y,w,h):
        for i in range(5):
            bar(x+w*i/4,y,.4,h,'#325065')
            bar(x,y+h*i/4,w,.4,'#325065')
    def hist():
        begin(60,L('How far can you move black?','Dove fissare il punto di nero?'),L('Use the image from page 39. In Light → Tones, keep White at 255. Make each test from the first row. Read from black at the left to white at the right. Height shows how often a tone occurs.','Usa la foto di pagina 39. In Luce → Toni lascia Bianco a 255. Riparti dalla prima riga per ogni prova. Leggi dal nero a sinistra al bianco a destra. L’altezza indica la frequenza di un tono.'))
        data=load('labs/hist')
        rows=[('NGC2174',0,'1.00',L('The sky peak sits clear of zero.','Il picco del cielo è staccato dallo zero.')),
              ('mid',0,'1.12',L('The peak moves right. The sky brightens.','Il picco va a destra. Il cielo si schiarisce.')),
              ('black',28,'1.00',L('The sky peak is lost. Undo this step.','Il picco è tagliato. Annulla la modifica.'))]
        for j,(k,b,g,note) in enumerate(rows):
            y=158+144*j
            d=data[k]
            peaks=d['peaks']
            assert len(set(peaks))==1
            text(32,y+10,L('Black ','Nero ')+str(b)+'    /    Gamma '+decimal(g),11.35,B,ink)
            text(563,y+10,note,10.45,R,teal,'r',w=310)
            pic(img(k),32,y+20,186.6,105,6)
            bar(228,y+20,335,105,dark,6)
            x=244
            grid(x,y+30,302,70)
            for c,values in enumerate(d['hist']):
                sc=math.log1p(max(values))
                plot(x,y+30,302,70,[math.log1p(v)/sc for v in values],['#ff8377','#66efb4','#84b8ff'][c],.85)
            text(x-2,y+116,'0',8,B,pale)
            text(395,y+116,L('RGB peak ','Picco RGB ')+str(peaks[0])+'   ·   '+decimal(f"{d['all_black_pct']:.2f}")+L('% pure black','% nero puro'),9,B,gold if j==2 else mint,'c')
            text(548,y+116,'255',8,B,pale,'r')
        row(608,L('Check both ends of the histogram','Controlla i due estremi dell’istogramma'),L('Watch the selected layer after processing finishes. If the sky piles up at the left edge, lower Black. If bright gas loses texture at the right edge, raise White or, on a linear stack, reduce Stretch. A few saturated star cores can still reach 255.','Guarda il livello selezionato a calcolo finito. Se il cielo si accumula a sinistra abbassa Nero. Se il gas brillante perde trama a destra alza Bianco o, su una ripresa lineare, riduci Stretch. Qualche nucleo stellare saturo può comunque raggiungere 255.'),h=4)
        tip(L('How to read these plots','Come leggere questi grafici'),L('Here we count every pixel of the final image. The app samples the layer. The vertical scale is logarithmic and normalised per channel. Compare peak positions. Pure black means all three channels are zero.','Qui contiamo ogni pixel della foto finale. L’app campiona il livello. La scala verticale è logaritmica e normalizzata per canale. Confronta la posizione dei picchi. Nel nero puro tutti e tre i canali valgono zero.'))
        foot(60)
    def curves():
        begin(61,L('Four curves on one nebula','Quattro curve sulla stessa nebulosa'),L('Start from page 39. Use Curves → Final → RGB with neutral levels. Enter the four outputs in order for inputs 32, 64, 128 and 192. The gold dots mark the handles.','Riparti da pagina 39. Usa Curve → Finale → RGB con livelli neutri. Inserisci le quattro uscite per gli ingressi 32, 64, 128 e 192 in ordine. I punti segnano i comandi della curva.'))
        instructions=[
          (L('Straight line','Retta neutra'),L('Keep this as a reference. Check the upper rim and the notch on the right before editing.','Tienila come riferimento. Guarda il bordo superiore e la rientranza a destra prima di intervenire.')),
          (L('Lift faint gas','Schiarisci il gas tenue'),L('Lift 64 only. If the sky becomes grainy, try 70 instead of 76 or apply the curve to Diffuse.','Alza solo il 64. Se emerge grana nel cielo prova 70 al posto di 76 o usa la curva su Diffuso.')),
          (L('Separate light and shade','Separa le luci dalle ombre'),L('Darken the low tones and raise the middle. If the rim breaks up, move 26 and 56 back towards 32 and 64.','Scurisci i toni bassi e alza i medi. Se il bordo si spezza riavvicina 26 e 56 a 32 e 64.')),
          (L('Soften the bright gas','Attenua il gas brillante'),L('Lower 192 to 180. Texture can return in bright areas that still hold detail. Clipped white stays white.','Abbassa 192 a 180. La trama può riemergere nelle zone chiare che la conservano. Il bianco saturo rimane bianco.'))]
        for j,(d,(title,desc)) in enumerate(zip(load('labs/curves'),instructions)):
            y=156+137*j
            bar(32,y,117,117,dark,7)
            grid(42,y+10,97,97)
            plot(42,y+10,97,97,[0,1],'#9fb5bb',.7)
            plot(42,y+10,97,97,d['lut'],mint,1.8)
            for nx,ny in zip([32,64,128,192],d['rgb']):
                pdf.setFillColor(HexColor(gold))
                pdf.circle(42+97*nx/255,H-y-107+97*ny/255,2.7,fill=1,stroke=0)
            pic(img('NGC2174' if j==0 else 'curve'+str(j)),157,y,156,117,7,(468,147,1116,633))
            text(329,y+14,title,fit(title,B,12.4,232),B,ink)
            text(329,y+35,'   /   '.join(str(f) for f in d['rgb']),11.35,B,teal)
            smallblock(329,y+56,desc,230,10.88,14.4,5)
        tip(L('If a handle stops','Se un punto si ferma'),L('Each output must be greater than the previous one. To lift a point past its neighbour, raise the neighbour first. After each change, compare with the straight line at the same zoom.','Le uscite devono restare crescenti. Per superare il punto vicino alza prima quello alla sua destra. Dopo ogni modifica confronta il risultato con la retta allo stesso ingrandimento.'))
        foot(61)
    def tones():
        begin(62,L('Levels or a curve?','Livelli o curva?'),L('Use Light → Tones for black, white or overall brightness. Use a curve when one range needs attention. Select Diffuse to change gas and dust separately from stars.','Usa Luce → Toni per il nero, il bianco o la luminosità generale. Scegli una curva per agire su una fascia di toni. Seleziona Diffuso per regolare gas e polvere separatamente dalle stelle.'))
        ex=[('M33','30   /   65   /   145   /   202',L('Lift the spiral arms','Dai luce ai bracci'),L('Set the output for 128 to 145. Compare the gaps between the arms. If the centre becomes flat, reduce the last output from 202 to 196.','Porta il 128 a 145. Confronta gli spazi tra i bracci. Se il centro si appiattisce abbassa l’ultima uscita da 202 a 196.')),
            ('IC443','32   /   70   /   141   /   197',L('Trace thin filaments','Segui i filamenti sottili'),L('Keep 32 fixed and lift 64 to 70. Compare the outer arc with a patch of sky. If both turn red, check the red channel before increasing saturation.','Lascia fisso 32 e porta 64 a 70. Confronta l’arco esterno con il cielo. Se entrambi virano al rosso controlla il canale rosso prima di alzare la saturazione.')),
            ('NGC2264','31   /   76   /   144   /   198',L('Hold the dark cone','Conserva il cono scuro'),L('Follow the edge of the cone. If its tip fades, lower the output at 64 from 76 towards 70 and inspect Diffuse again.','Segui il bordo del cono. Se la punta sbiadisce abbassa l’uscita del 64 da 76 verso 70 e controlla di nuovo Diffuso.')),
            ('M42','32   /   69   /   132   /   190',L('Keep the core textured','Mantieni la trama del nucleo'),L('Lift 64 to 69 and hold the top close to the diagonal. If the core is white, go back to the highlight controls before trying a steeper curve.','Porta 64 a 69 e resta vicino alla diagonale in alto. Se il nucleo diventa bianco torna ai comandi delle alte luci prima di aumentare la pendenza.'))]
        for j,(k,s,t,d) in enumerate(ex):
            y=155+137*j
            if k=='M42':
                pic(img('M42'),32,y,135,119,6,(105,224,621,679))
            else:
                pic(Path('assets/panels')/(k+'_preset_final.png'),32,y,135,119,6)
            text(184,y+14,k+'   /   '+t,12.2,B,ink)
            text(184,y+36,L('Diffuse RGB','RGB su Diffuso')+'     '+s,10.7,B,teal)
            smallblock(184,y+59,d,370,11.1,15.2,4)
        tip(L('Use these values once','Applica i valori una volta sola'),L('These are the RGB outputs already stored in the four example presets. If you loaded one, inspect its Diffuse curve before making changes. Leave Final neutral for this comparison.','Le quattro regolazioni di esempio includono già queste uscite RGB. Se ne hai caricata una esamina la curva del Diffuso prima di modificarla. Per il confronto tieni neutro Finale.'))
        foot(62)
    def psf():
        pages[63]=[L('Tune deconvolution without rings','Regolare la deconvoluzione senza anelli'),'m33_deconv_more',
        L('Open M33 from page 40. In Details → Deconvolution, turn on Adaptive deconvolution and scroll down. The screen shows the four starting values before these tests.','Apri M33 da pagina 40. In Dettagli → Deconvoluzione attiva Deconvoluzione adattiva e scorri verso il basso. Lo schermo mostra i quattro valori di partenza prima delle prove.'),
        [(L('Keep the measured blur','Parti dalla misura'),L('PSF scale 100% uses the measured blur width. Start with Diffuse 50% and Stars 25%. If rims appear, try PSF scale 95%. Test 105% only if structures still look soft and the sky is clean.','Scala PSF al 100% usa la larghezza misurata. Parti da Diffuso 50% e Stelle 25%. Se compaiono bordi prova Scala PSF al 95%. Prova 105% solo se le strutture restano morbide e il cielo è pulito.')),
        (L('Separate noise from detail','Distingui la grana dai dettagli'),L('Leave Fine at 0% in Scales. If tiny specks appear in empty sky, try Noise threshold 20%. For a noisy stack, try Regularisation 120% to limit amplification. Inspect the same faint arm each time.','In Scale lascia Fine a 0%. Se nel cielo vuoto compaiono puntini prova Soglia rumore 20%. Su una ripresa rumorosa prova Regolarità 120% per limitare l’amplificazione. Controlla ogni volta lo stesso braccio debole.')),
        (L('Check for a dark ring','Cerca un anello scuro'),L('Try Ring protection 35% on a bright star. If the rim remains, lower Stars in steps of five points. For a double edge in the dust, lower Diffuse. Compare with the correction off.','Prova Anti anelli al 35% su una stella luminosa. Se resta un bordo abbassa Stelle a passi di cinque punti. Per un contorno doppio sulla polvere abbassa Diffuso. Confronta con la correzione spenta.'))],
        L('Change one setting at a time and wait for the full result. A larger PSF scale assumes a wider blur. For stars that are already sharp, try Stars at 0% while keeping Diffuse active.','Modifica un valore per volta e attendi il risultato. Una Scala PSF maggiore presume una sfocatura più larga. Con stelle già nitide prova Stelle allo 0% lasciando attivo Diffuso.'),
        L('Keep one reference patch','Tieni un riferimento fisso')]
        lesson(63)
    def triptych(n,title,intro,rows,rect,tag,note):
        begin(n,title,intro)
        for j,(k,t,values,d) in enumerate(rows):
            y=158+182*j
            if j:bar(32,y-14,531,.6,line)
            pic(img(k),32,y,240,153,6,rect)
            text(288,y+14,f'{j+1:02}   '+t,fit(f'{j+1:02}   '+t,B,12.6,273),B,ink)
            bottom=smallblock(288,y+38,values,273,10.65,14.4,3,B,teal)
            bottom=smallblock(288,bottom+23,d,273,11,15,5)
            assert bottom<y+156,(n,j,bottom-y)
        tip(tag,note)
        foot(n)
    def deconv():
        triptych(64,L('M33 at three strengths','Tre prove su M33'),L('Use the same arm below the nucleus. Keep the example preset and vary only the controls listed here. Enlarge this page to see how grain changes between the knots.','Segui lo stesso braccio sotto il nucleo. Mantieni le impostazioni di esempio e varia solo i comandi indicati. Ingrandisci la pagina per osservare la grana tra i nodi.'),
        [('deconv0',L('Start with a reference','Crea un riferimento'),L('Adaptive deconvolution off','Deconvoluzione adattiva disattivata'),L('Locate one bright knot and an adjoining dark lane. Check how far the lane runs before it fades. The profile still applies its own local contrast.','Scegli un nodo luminoso e una striscia di polvere adiacente. Seguila fin dove sfuma. Il profilo applica ancora il proprio contrasto locale.')),
        ('deconv1',L('Try a gentle pass','Prova una correzione lieve'),L('Diffuse 50% · Stars 25% · PSF scale 100%','Diffuso 50% · Stelle 25% · Scala PSF 100%'),L('Turn Adaptive deconvolution back on. Try Ring protection 35%, Noise threshold 20% and Regularisation 120%. Keep the change only if the lane is easier to trace.','Riattiva Deconvoluzione adattiva. Prova Anti anelli 35%, Soglia rumore 20% e Regolarità 120%. Mantieni la modifica se la striscia è più leggibile.')),
        ('deconv2',L('Recognise overcorrection','Riconosci gli eccessi'),L('Diffuse 100% · Stars 100% · PSF scale 160%','Diffuso 100% · Stelle 100% · Scala PSF 160%'),L('This stress test uses Regularisation 40%, Fine +80% and both safeguards at 0%. Inspect the granular patches between knots. Return to the middle row before making further changes.','Qui Regolarità è al 40%, Fine a +80%, Anti anelli e Soglia rumore a zero. Osserva la grana fra i nodi. Prima di procedere torna ai valori della seconda prova.'))],
        (494,708,696,837),L('What the engine measured','Che cosa ha misurato il motore'),L('For this M33 image the engine used 483 star profiles. The median full width at half maximum was 5.22 working pixels. The 18 matches in Field information serve a different purpose. They locate the photograph.','Su M33 il motore ha usato 483 profili stellari. La larghezza mediana a metà altezza era di 5,22 pixel di lavoro. Le 18 corrispondenze nelle informazioni del campo servono invece a localizzare la foto.'))
    def stars():
        triptych(65,L('How small can the stars go?','Quanto ridurre le stelle?'),L('Use IC 443 from page 44. Keep Reduction at 81% in Stars → Separate. Adjust the four controls below in Stars → Profile. Track the same small stars near the bright one.','Usa IC 443 da pagina 44. In Stelle → Separa mantieni Riduzione all’81%. Regola i quattro valori in Stelle → Profilo. Segui le stesse stelle deboli accanto a quella luminosa.'),
        [('star0',L('Start at a known size','Parti da una misura nota'),L('Diameter 100% · Brightness 100%','Diametro 100% · Luminosità 100%'),L('Set Faint stars and Reduce haloes to 0%. This shows the existing separation. Compare the bright core with the nearest small stars. Use the original to check for missing points.','Porta Stelle deboli e Riduci aloni a 0%. Resta la separazione impostata. Confronta il nucleo con le stelle vicine. Cerca nell’originale i punti che sembrano mancare.')),
        ('IC443',L('Balance the field','Equilibra il campo'),L('Diameter 84% · Brightness 88%','Diametro 84% · Luminosità 88%'),L('Use Faint stars 30% and Reduce haloes 40%. To preserve a close pair, raise Faint stars first. To keep the cloud bright, leave Diffuse at full opacity.','Usa Stelle deboli 30% e Riduci aloni 40%. Per conservare una coppia stretta alza prima Stelle deboli. Per mantenere luminosa la nube lascia Diffuso alla massima opacità.')),
        ('star2',L('Spot lost companions','Ritrova le compagne'),L('Diameter 60% · Brightness 55%','Diametro 60% · Luminosità 55%'),L('Faint stars 0% and Reduce haloes 85% push the test too far. Raise Brightness first. If a point is missing from Stars as well, review separation on page 28.','Stelle deboli 0% e Riduci aloni 85% sono una prova estrema. Rialza prima Luminosità. Se il punto manca anche in Stelle ricontrolla la separazione a pagina 28.'))],
        (1175,489,1433,654),L('Check a full-size export','Controlla il file a piena risoluzione'),L('When working on a large TIFF, compare the exported PNG at 100% with the original. If a bright star has a dark ring, undo the last halo change. Keep genuine nebulosity around the star.','Con un TIFF grande confronta il PNG esportato al 100% con l’originale. Se una stella brillante ha un anello scuro annulla l’ultima modifica agli aloni. Conserva la nebulosità reale intorno alla stella.'))
    def compare(n,t,intro,panels,topics,tag,advice):
        begin(n,t,intro)
        for j,(k,label,rect) in enumerate(panels):
            x=32+271*j
            bar(x,153,260,184,dark,7)
            text(x+10,172,label,9.7,B,mint,w=240)
            pic(k,x+5,181,250,151,5,rect)
        for j,(heading,desc) in enumerate(topics):
            row(367+114*j,f'{j+1:02}    '+heading,desc,h=4)
            if j<2:bar(32,454+114*j,531,.6,line)
        tip(tag,advice)
        foot(n)
    def cloud():
        rect=(510,135,949,400)
        compare(66,L('Where did the faint gas go?','Dov’è finito il gas più tenue?'),L('Compare the upper edge of NGC 2174. The left crop uses full noise reduction with the four controls below at zero. The right crop uses the settings from page 39.','Confronta il bordo superiore di NGC 2174. A sinistra il dosaggio del rumore è al massimo e gli altri quattro comandi indicati sono a zero. A destra trovi i valori di pagina 39.'),
        [(img('cloud0'),L('A    /    AMOUNT 100%','A    /    DOSAGGIO 100%'),rect),(img('NGC2174'),L('B    /    AMOUNT 90% + PROTECTION','B    /    DOSAGGIO 90% + PROTEZIONE'),rect)],
        [(L('Protect the gas during noise reduction','Proteggi il gas durante la riduzione del rumore'),L('In Details → Noise lower Amount to 90%. Raise Faint nebulosity to 30%. This reduces smoothing in faint structures. Follow a continuous rim and check whether it still joins the brighter cloud.','In Dettagli → Rumore abbassa Dosaggio al 90%. Alza Veli deboli al 30% per ridurre la levigatura sulle strutture tenui. Segui un bordo continuo e osserva se resta collegato alla nube luminosa.')),
        (L('Clean the empty sky separately','Pulisci a parte il cielo vuoto'),L('Try Sky only 25%. Move to a nearby patch without gas. If the grain there settles while the edge stays visible, leave Amount alone. In Light → Sky set Softness to 25% for a gentler transition.','Prova Solo cielo al 25%. Controlla una zona vicina senza gas. Se la grana si attenua e il bordo si vede ancora, lascia invariato il Dosaggio. In Luce → Cielo usa Morbidezza al 25% per raccordare il bordo.')),
        (L('Lift only what survives','Schiarisci il segnale rimasto'),L('In Light → Sky try Faint nebulosity at 15%. Here the control brightens faint emission. If patches of empty sky take on colour or the dark notch fills in, lower it by five points.','In Luce → Cielo prova Veli deboli al 15%. Qui il comando schiarisce l’emissione. Se il cielo vuoto si colora o la rientranza scura si riempie, abbassalo di cinque punti.'))],
        L('Check the original at the same scale','Controlla l’originale alla stessa scala'),L('The difference can be subtle. Look for an existing shape in the source and inspect it in Diffuse. If the shape only appears with a strong lift, return to a gentler setting.','La differenza può essere lieve. Identifica una forma presente nell’originale e cercala in Diffuso. Se la riconosci soltanto dopo un aumento forte, torna a una regolazione più delicata.'))
    def rays():
        rect=(24,196,836,664)
        compare(67,L('A star with and without spikes','Una stella con e senza raggi'),L('These views show the same star near the Cone Nebula at 173%. Open Stars → Spikes. Page 30 shows the complete panel with the effect switched on.','Le due viste mostrano la stessa stella brillante vicino alla nebulosa Cono al 173%. Apri Stelle → Spike. A pagina 30 trovi il pannello completo con l’effetto attivo.'),
        [('spikes_off',L('A    /    STRENGTH 0%','A    /    INTENSITÀ 0%'),rect),('spiked_detail',L('B    /    STRENGTH 100%','B    /    INTENSITÀ 100%'),rect)],
        [(L('Reproduce the two views','Riproduci le due viste'),L('Use NGC 2264 from page 42. Set Profile spikes to 0% if available. Set Length 160%, Angle 12° and Threshold 55%. Move Strength from 0% to 100%. Wait for the four rays to appear.','Usa NGC 2264 di pagina 42. Se disponibile, porta Dal profilo a 0%. Imposta Lunghezza 160%, Angolo 12° e Soglia 55%. Sposta Intensità da 0% a 100%. Attendi la comparsa dei quattro raggi.')),
        (L('Choose how many stars to affect','Scegli quante stelle coinvolgere'),L('At 80%, only peaks reaching at least 80% of the brightest candidate qualify. Lower Threshold to include more stars. The app skips nearby duplicates and adds rays to at most twelve stars, depending on image size.','All’80% sono ammessi i picchi che raggiungono almeno l’80% del più luminoso. Abbassa Soglia per includere più stelle. L’app evita i duplicati vicini e aggiunge raggi a un massimo di dodici stelle in base alle dimensioni della foto.')),
        (L('Keep the subject clear','Lascia leggibile il soggetto'),L('For a subtler effect try Strength 25%, Length 100% and Threshold 80%. Adjust Angle so the rays miss the tip of the cone. If a ray covers a companion, shorten it before reducing brightness.','Per un effetto più discreto prova Intensità 25%, Lunghezza 100% e Soglia 80%. Regola Angolo per evitare la punta del cono. Se un raggio copre una compagna accorcialo prima di attenuarlo.'))],
        L('Keep a clean copy','Conserva una copia pulita'),L('These rays are decorative. Keep the original data. To make a second export without added rays, set Strength and Profile spikes to zero and wait for processing to finish.','I raggi sono decorativi. Conserva i dati originali. Per una seconda esportazione senza raggi aggiunti porta a zero Intensità e Dal profilo e attendi la fine dello sviluppo.'))
    def checklist():
        title=L('Files, checks and further reading','File, verifiche e riferimenti')
        dest(N,title)
        hdr(L('RESOURCES','RISORSE'),'SKYCROME     /     '+version.upper())
        text(32,87,title,fit(title,B,25.7,531),B,ink)
        smallblock(32,115,L('Open a source file below to follow the examples on pages 38–47. Download the original file from GitHub before opening it in Skycrome.','Apri uno dei file qui sotto per seguire gli esempi alle pagine 38–47. Da GitHub scarica il file originale prima di aprirlo in Skycrome.'),531,11.75,16,2)
        repo='https://github.com/popoloni/skycrome/'
        examples=[('NGC 2174',L('Monkey Head','Testa di Scimmia'),'PNG','mobile-app/demo/NGC2174.png'),('M33',L('Triangulum','Triangolo'),'JPEG','examples/M33/input.jpg'),('NGC 2264',L('Cone','Cono'),'WebP','examples/NGC2264/input.webp'),('IC 443',L('Jellyfish','Medusa'),'WebP','examples/IC443/input.webp'),('M42',L('Orion mosaic','Mosaico di Orione'),'TIFF','examples/M42/input.tif')]
        for i,(ident,name,fmt,s) in enumerate(examples):
            y=154+33*i
            bar(32,y,531,30,box if i%2==0 else '#edf3f7',4)
            text(44,y+20,ident,11,B,teal)
            text(144,y+20,name,11,R,ink)
            text(385,y+20,fmt,10,B,grey)
            text(547,y+20,L('Open file','Apri file')+'    →',10.3,B,teal,'r')
            url(repo+'blob/main/'+s,32,y,531,30)
        row(353,L('Before you export','Prima di esportare'),L('Compare Final, Diffuse and Stars at the same zoom. Check a small companion, a dark lane and a bright core. If any of them vanished, undo the last change. Save the settings on page 48.','Confronta Finale, Diffuso e Stelle allo stesso ingrandimento. Controlla una compagna, una banda scura e un nucleo brillante. Se spariscono, annulla l’ultima modifica. Salva i valori come a pagina 48.'))
        row(452,L('After you export','Dopo l’esportazione'),L('Reopen the saved image. For a large TIFF check the actual pixel dimensions on page 50. Inspect bright stars for rings and the sky for harsh transitions. Keep the source alongside the finished image.','Riapri l’immagine salvata. Per un TIFF grande verifica le dimensioni in pixel come a pagina 50. Cerca anelli sulle stelle e stacchi bruschi nel cielo. Conserva l’originale insieme al risultato.'))
        text(32,549,L('SOURCE FILES AND ATTRIBUTION','FILE SORGENTE E ATTRIBUZIONI'),9.6,B,teal)
        links=[(L('Examples and settings','Esempi e regolazioni'),repo+'tree/main/examples'),(L('Skycrome source code','Codice di Skycrome'),repo+'tree/'+('feature/adaptive-learning')),(L('Catalogue credits','Fonti del catalogo'),repo+'blob/main/cataloghi/CREDITI.md'),(L('Catalogue licence','Licenza del catalogo')+'  ·  CC BY-SA 4.0','https://creativecommons.org/licenses/by-sa/4.0/')]
        for i,(s,u) in enumerate(links):
            x=32+i%2*271
            y=565+i//2*44
            bar(x,y,260,39,dark,5)
            text(x+11,y+24,s,fit(s,B,10.45,218),B,white)
            text(x+247,y+24,'→',12,B,mint,'r')
            url(u,x,y,260,39)
        text(32,677,L('Photographs and processing examples from the Skycrome project.','Fotografie ed esempi di elaborazione dal progetto Skycrome.'),10.55,R,grey)
        tip(L('About this edition','Questa edizione'),(L('The shared lessons use 3.1.3. The adaptive chapter covers 3.2.0 beta 6.','Le lezioni comuni usano la 3.1.3. Il capitolo adattivo riguarda la 3.2.0 beta 6.'))+L(' Screens show the editor in a browser with simulated iOS file selection. System panels can vary by device.',' Le schermate mostrano l’editor nel browser con la scelta dei file iOS simulata. I pannelli di sistema possono variare.'))
        foot(N,L('Resources','Risorse'))
    cover()
    contents()
    for i in range(3,56): lesson(i)
    practice()
    maps()
    cat(58)
    cat(59)
    hist()
    curves()
    tones()
    psf()
    deconv()
    stars()
    cloud()
    rays()
    for i in range(68,74):lesson(i)
    checklist()
    pdf.save()
    return sorted(used)


def filename(language):
    return 'Skycrome_' + ('Guide_' if language == 'en' else 'Manuale_') + VERSION + '.pdf'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--language', choices=['en', 'it', 'both'], default='both')
    parser.add_argument('--output', type=Path, help='Single PDF destination (English by default)')
    parser.add_argument('--compare', type=Path, help='Compare a single build with an existing PDF')
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--compact', action='store_true', help='Use the reading edition (default)')
    mode.add_argument('--full', action='store_true', help='Embed full comparison frames')
    args=parser.parse_args()
    if not __debug__:
        parser.error('Use normal Python mode to enable layout checks.')
    targets=['en','it'] if args.language=='both' else [args.language]
    if args.output or args.compare:
        targets=targets[:1]
    reference=args.compare.resolve() if args.compare else None
    target=args.output.resolve() if args.output else None
    if target and target.suffix.lower() != '.pdf':
        parser.error('Select a PDF destination.')
    os.chdir(ROOT)
    for language in targets:
        output=target or (OUT/'full' if args.full else OUT)/filename(language)
        if output==reference:
            parser.error('Keep output and reference separate.')
        output.parent.mkdir(exist_ok=True,parents=True)
        with TemporaryDirectory(dir=output.parent) as tmp:
            draft=Path(tmp)/'draft.pdf'
            assets=draw(language,draft,args.full)
            if reference and reference.read_bytes()!=draft.read_bytes():
                raise ValueError(f'PDF differs from {reference}')
            draft.replace(output)
            output.with_suffix('.assets').write_text('\n'.join(assets)+'\n',encoding='utf-8')
        print(output,output.stat().st_size,flush=True)


if __name__ == '__main__':
    main()
