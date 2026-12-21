"""Esercizio combinato su una foto. Gli estremi servono al collaudo numerico."""
import json
from pathlib import Path
import sys
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import Skycrome_v2_5_0 as app


def test(path):
    frame,info=app.load_frame(str(path))
    info.update(app.read_hints(path))
    info,plate=app.analyze_frame(frame,info)
    original=frame.copy()
    profile=app.profiles_for(info)[info['suggested_profile']]
    rows=[]
    for index,name in [(1,'massimi'),(0,'minimi')]:
        knobs={k:v[index] for k,v in app.ADVANCED_RANGES.items()}
        # Keep the layers visible even for the low-end case.
        if index==0:
            knobs.update(star_light=70,stars_opacity=95,diffuse_opacity=90)
        knobs['blend']='screen' if index else 'add'
        options=dict(profile,advanced=knobs,deconvolution=True,
                     diffuse_finish={'red':[36,70,128,194]},stars_finish={'contrast':-8},
                     finish={'gamma':1.04})
        progress=app._IOSRenderProgress()
        def verify(a):
            assert np.isfinite(a).all() and a.min()>=0 and a.max()<=1
        with np.errstate(divide='raise',invalid='raise',over='raise'):
            total,base,stars,sources,report=app.process_frame(
                frame,info,options,progress,plate=plate,display_sink=verify)
            np.testing.assert_array_equal(frame,original)
            np.testing.assert_array_equal(np.asarray(total),np.asarray(base,dtype=np.int16)+np.asarray(stars))
            for preview in (0,1):
                sample=app.layer_preview(progress.layers,preview,total.size,sources,options)
                assert sample.mode=='RGB' and max(sample.size)<=620
        rows.append(dict(caso=name,campo=info.get('field_target'),dimensioni=total.size,
                         sorgenti=len(sources),spike=report.get('advanced_spike_count',0),
                         somma_esatta=True,originale_invariato=True,controlli=knobs))
    return rows


if __name__=='__main__':
    print(json.dumps(test(Path(sys.argv[1])),indent=2,ensure_ascii=False))
