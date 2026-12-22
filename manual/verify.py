"""Verify both built guides and their local project links."""
from pathlib import Path
import json,re,os,sys
from build import ROOT, OUT, N, filename
import pymupdf as fitz
import pypdf

os.chdir(ROOT)
directory=OUT/'full' if '--full' in sys.argv else OUT
catalog=json.loads(Path('labs/catalog.json').read_text())
assert len(catalog)==199
hist=json.loads(Path('labs/hist.json').read_text())
assert [hist[k]['peaks'] for k in ['NGC2174','mid','black']]==[[19]*3,[25]*3,[0]*3]
assert round(hist['black']['all_black_pct'],2)==85.96
assert all(round(hist[k]['all_black_pct'],2)==0 for k in ('NGC2174','mid'))
for d in json.loads(Path('labs/curves.json').read_text()):
    assert len(d['lut'])==256 and [round(255*d['lut'][i]) for i in [32,64,128,192]]==d['rgb']
    assert all(0<=a<=b<=1.00001 for a,b in zip(d['lut'],d['lut'][1:]))
files=[directory/filename(k) for k in ('en','it')]
by_language={}
for file in files:
    en='_Guide_' in file.name
    lang='en' if en else 'it'
    n=N
    m=file.with_suffix('.assets').read_text().splitlines()
    for path in m:
        assert Path(path).exists() and (not path.startswith('assets/screens/') or path.startswith('assets/screens/'+lang+'/'))
    assert all(('assets/screens/'+lang+'/'+k+'.png') in m for k in ['spikes_off','spiked_detail','map_orion_full','map_horse_full'])
    by_language[lang]={k.split('/')[-1] for k in m}
    doc=fitz.open(file)
    pdf=pypdf.PdfReader(file,strict=True)
    assert len(doc)==len(pdf.pages)==n
    assert {t[-1] for t in doc.get_toc()}==set(range(1,n+1))
    refs={p.indirect_reference.idnum:i for i,p in enumerate(pdf.pages,1)}
    internal,urls=0,set()
    total=[]
    for i,p in enumerate(doc,1):
        links=set()
        page=pdf.pages[i-1]
        for obj in page.get('/Annots',[]):
            an=obj.get_object()
            a,b,c,d=an['/Rect']
            assert 0<=a<c<=595 and 0<=b<d<=842
            if '/Dest' in an:
                links.add(refs[an['/Dest'][0].idnum])
                internal+=1
            else:
                u=an['/A']['/URI']
                assert u.startswith(('https://github.com/popoloni/skycrome/','https://creativecommons.org/'))
                urls.add(u)
                if '/blob/main/' in u:
                    assert (ROOT.parent/u.split('/blob/main/')[-1]).is_file(),u
        if i<n:assert i+1 in links
        if i>2:assert {1,2,i-1}<=links
        if i==2:assert set(range(3,58))|{n}<=links
        if i==56:assert set(range(57,N))<=links
        if i not in (2,56,58,59,n):assert p.get_images(),i
        for w in p.get_text('words'):
            assert 25<w[0]<w[2]<571 and 15<w[1]<w[3]<829,(i,w)
        text=p.get_text()
        assert len(text)>200 and not re.search('\ufffd|\\{version\\}|\\{\\w+\\}',text)
        if en:
            assert not re.search(r'\b(Apri|Sviluppo|Stelle|Dettagli|Tocca|Toni|Separa|Regola|Indice|Mappa|Pagina|Luce|Immagine|Diffuso|Stelle|Cielo|Colore|Diario|Raggi|Usa|Nero|Bianco|Vedi|Nebulosa|Profilo|Premi|Annulla|Italiano|Fotografia|Rosso|Verde|Soglia|Salva|Fusione|Esempio|Foto|Prova|Riduzione)\b',text,re.I),(file,i)
        total.append(text)
        assert len(set(p.get_pixmap(matrix=fitz.Matrix(.25,.25)).samples))>75
    idx='\n'.join(total[57:59])
    found=set(re.findall(r'(?:NGC|IC|M|B)\d+',idx))
    assert set(catalog)<=found,set(catalog)-found
    assert len(urls)==9
    print(file.name,'pages',n,'bookmarks',len(doc.get_toc()),'internal links',internal,'external links',len(urls),'images',len(m),'MB',round(file.stat().st_size/1e6,1),flush=True)
assert by_language['en']==by_language['it']
