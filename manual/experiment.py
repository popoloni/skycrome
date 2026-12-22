"""Recompute the teaching examples in the actual Skycrome engine."""
import json, tempfile,sys
from pathlib import Path
from copy import deepcopy
import numpy as np
from PIL import Image
root=Path(sys.argv[1] if len(sys.argv)>1 else Path(__file__).resolve().parents[1]).resolve()
sys.path[:0]=[str(root/'examples'),str(root),str(root/'mobile-app')]
from run import Frame,INPUTS
from cielo.catalog import _AT_CONES,_AT_TARGETS
from cielo.algorithms.finish import finish_lut
out=Path(__file__).resolve().parent/'labs'
out.mkdir(exist_ok=True)
curves=[[32,64,128,192],[32,76,128,192],[26,56,138,202],[32,66,125,180]]
def put(name,obj): (out/(name+'.json')).write_text(json.dumps(obj,indent=2,ensure_ascii=False))
put('catalog',dict(sorted((s,_AT_TARGETS[s][:3]) for s in _AT_CONES)))
put('curves',[dict(rgb=v,lut=list(map(float,finish_lut(dict(rgb=v),256)[:,0]))) for v in curves])
data={}
for t in ['NGC2174','M33','IC443','NGC2264','M42']:
  recipe=json.loads((root/'examples'/t/'recipe.json').read_text())
  with tempfile.TemporaryDirectory() as work:
    f=Frame.load(INPUTS[t],work,max_side=2048)
    d=f.describe()
    plate={k:v for k,v in f.plate.items() if k not in ('pairs','wcs')}
    print(t,plate['matches'],plate['arcsec_per_pixel'],plate['rms_px'],flush=True)
    def render(key,adv={},**opt):
      r=deepcopy(recipe)
      r['options'].setdefault('advanced',{}).update(adv)
      r['options'].update(opt)
      with tempfile.TemporaryDirectory(dir=work) as step:
        res=f.render(r,dict(layers=True,compare=False,solve=False,png16=False,master=False),step,progress=lambda *x:None)
        im,base,stars=res[:3]
        a=np.array(im)
        assert np.array_equal(a,np.array(base,dtype=np.uint16)+np.array(stars))
        if key==t: assert np.array_equal(a,np.array(Image.open(root/'examples'/t/'final.png')))
        if key not in ('M33', 'NGC2264'):
            im.save(out/(key+'.png'))
        meta={k:v for k,v in res[-1].items() if k.startswith(('psf','deconv','restoration'))}
        print(key,im.size,meta.get('psf_samples'),meta.get('psf_fwhm_px_p10_med_p90'),flush=True)
        data[key]=dict(target=t,advanced=adv,overrides=opt,measured=meta,clip=[int((a==level).all(axis=2).sum()) for level in (0,255)],size=im.size)
        report=out.parents[1]/'build'/'manual-measure.json'
        report.parent.mkdir(exist_ok=True)
        report.write_text(json.dumps(data,indent=2),encoding='utf-8')
    render(t)
    if t=='NGC2174':
      render('black',finish=dict(black=28))
      render('mid',finish=dict(gamma=1.12))
      for i,p in enumerate(curves[1:],1):render('curve'+str(i),finish=dict(rgb=p))
      render('cloud0',dict(sky_softness=0,faint_lift=0,preserve_faint=0,sky_denoise=0),noise_amount=1.0)
    if t=='M33':
      render('deconv0',deconvolution=False)
      render('deconv1',dict(regularization=120,ring_guard=35,deconv_threshold=20),deconv_detail=.5,deconv_stars=.25)
      render('deconv2',dict(regularization=40,psf_scale=160,ring_guard=0,deconv_threshold=0,fine_detail=80),deconv_detail=1.,deconv_stars=1.)
    if t=='IC443':
      render('star0',dict(star_size=100,star_light=100,protect_stars=0,halo_reduction=0))
      render('star2',dict(star_size=60,star_light=55,protect_stars=0,halo_reduction=85))
