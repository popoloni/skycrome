"""Measure full layer values for plots independently of the sampled display."""
from PIL import Image
from pathlib import Path
import numpy as np,json
labs=Path(__file__).resolve().parent/'labs'
out={}
for p in sorted(labs.glob('*.png')):
    a=np.asarray(Image.open(p))
    h={k:v for k,v in [('all_black_pct',float(100*np.mean(np.all(a==0,axis=2)))),('peaks',[int(np.argmax(np.bincount(b.ravel(),minlength=256))) for b in a.transpose(2,0,1)])]}
    h['hist']=[np.bincount(b.ravel(),minlength=256).tolist() for b in a.transpose(2,0,1)]
    out[p.stem]=h
    print(p.stem,round(h['all_black_pct'],2),h['peaks'])
(labs/'hist.json').write_text(json.dumps(out,sort_keys=True)+'\n')
