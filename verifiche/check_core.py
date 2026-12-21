"""Desktop smoke checks for the Skycrome engine. Run python check_core.py path/to/script.py"""
import ast, sys, json, importlib.util
from pathlib import Path
import numpy as np
from PIL import Image
spec = importlib.util.spec_from_file_location('dwarf',sys.argv[1])
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
assert m.VERSION=='2.5.0'
if sys.version_info[:2] >= (3,10):
    ast.parse(Path(sys.argv[1]).read_text(encoding='utf-8'),feature_version=(3,10))
rng=np.random.RandomState(7)
fields=[
    np.zeros((24,57,3),np.float32),
    np.ones((30,24,3),np.float32),
    np.full((112,125,3),.9999,np.float32),
    rng.uniform(0, .35,(79,137,3)).astype(np.float32),
    np.repeat(rng.uniform(.09,.15,(176,240,1)),3,axis=2).astype(np.float32),
    np.repeat(np.linspace(0,1,264).reshape(1,-1,1),104,axis=0).repeat(3,axis=2).astype(np.float32),
]
all_off={k:0 for k in m._IOS_NUMBERS}
all_off.update({k:False for k in m._IOS_SWITCHES})
def run(rgb,opts,linear=False):
    before=rgb.copy()
    rendered=[]
    im,base,stars,sources,report=m.process_frame(rgb,dict(linear=linear,format='FITS' if linear else 'PNG'),
        options=opts,progress=lambda _:None,display_sink=rendered.append)
    assert np.array_equal(rgb,before)
    assert len(rendered)==1 and np.isfinite(rendered[0]).all() and rendered[0].min()>=0 and rendered[0].max()<=1
    assert im.size==base.size==stars.size==rgb.shape[1::-1]
    assert np.array_equal(np.asarray(im),np.asarray(base,dtype=int)+np.asarray(stars,dtype=int))
    assert np.array_equal(np.asarray(im),np.rint(rendered[0]*255))
    assert report['separation_max_abs_error']<1.e-6
    return np.asarray(im),report
count=0
for j,img in enumerate(fields):
    for linear in (False,True):
        for profile in m._ios_profile_options(linear).values():
            out,_=run(img,profile,linear)
            count+=1
            if j in (0,1,2,4,5): assert np.max(out.max(axis=2)-out.min(axis=2))<=1
    out,_=run(img,all_off)
    assert np.array_equal(out,np.rint(img*255))
    a,_=run(img,None)
    b,_=run(img,m._ios_profile_options(False)['Nebulosa intensa'])
    assert np.array_equal(a,b)
for k in m._IOS_NUMBERS:
    try: run(fields[0],dict(all_off,**{k:float('nan')}))
    except ValueError: pass
    else: raise AssertionError('NaN '+ k)
# Moderate and bright pairs, plus an isolated oversampled star.
y,x=np.mgrid[:204,:304]
q=.14 + .89*np.exp(-((x-92.)**2+(y-101.)**2)/20.) + .89*np.exp(-((x-100.)**2+(y-101.)**2)/20.)
q+=.72*np.exp(-((x-230.)**2+(y-104.)**2)/5.)
img=np.clip(np.repeat(q[...,None],3,axis=2),0,1).astype(np.float32)
star_pixels=[]
for level in (0.,.40,.75,.95,1.):
    out,_=run(img,dict(all_off,star_reduction=level,dense_stars=True))
    assert out[104,230,0]>80
    star_pixels.append(int((out[85:120,213:246,0]>64).sum()))
assert all(a>=b for a,b in zip(star_pixels,star_pixels[1:]))
assert star_pixels[0]>star_pixels[-1]
print(json.dumps(dict(profile_runs=count, exact_bypasses=len(fields), default_equivalence=len(fields), invalid_numeric_controls=len(m._IOS_NUMBERS), stellar_area_over_64=star_pixels),indent=2))
