"""Esercizio dei controlli 2.5 su pannello simulato, file reali e versione singola."""
import sys
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import numpy as np
from PIL import Image
import Skycrome_v2_5_0 as single
from cielo import api
from cielo.ui import pythonista, advanced_panel
from tests import test_navigation
from tests.test_finish_ui import fake_ui, press, tab
from tests.test_processing import _scene


class MixerTests(unittest.TestCase):
    def setUp(self):
        image = np.uint8(_scene()*255)
        self.photo = Image.fromarray(image)
        self.views = tuple(api.finish_views(Image.fromarray(a)) for a in
                           (image//2, image-image//2))
        self.opts = api.standard_profiles(False)['Delicato']

    def test_controls_accessible_once(self):
        for app in [single,advanced_panel]:
            pages = [fields for _,group in app._MIX_PAGES for _,fields in group]
            pages.extend(fields for _,fields in app._DEVELOP_PAGES)
            keys = [k for fields in pages for k,_ in fields]
            self.assertCountEqual(keys,api.ADVANCED_RANGES.keys())
            self.assertTrue(all(1<=len(fields)<=4 for fields in pages))

    def test_composer(self):
        opts = dict(self.opts,advanced=dict(psf_scale=125,blend='screen',star_size=92))
        def interact(panel):
            self.assertEqual(panel.channel.selected_index,1)
            self.assertTrue(panel.plot.hidden)
            first = panel.photo.image.tobytes()
            tab(panel.channel,0)
            self.assertNotEqual(first,panel.photo.image.tobytes())
            tab(panel.tabs,2)
            diameter = panel.tools[0][2]
            diameter.value = .3
            press(diameter)
            self.assertIn('80%',panel.tools[0][0].text)
            press(panel.toggle)
            self.assertEqual(first,panel.photo.image.tobytes())
            press(panel.toggle)
            press(panel.zoom)
            self.assertEqual(panel.photo.image.size,self.views[0][1].size)
            for i,(_,group) in enumerate(advanced_panel._MIX_PAGES):
                tab(panel.tabs,i)
                for j,(_,fields) in enumerate(group):
                    if i:
                        tab(panel.channel,j)
                    self.assertEqual(sum(not t[0].hidden for t in panel.tools),len(fields))
                    for row in panel.tools[:len(fields)]:
                        press(row[3] if row[3].enabled else row[1])
            press(panel.reset)
            tab(panel.tabs,0)
            self.assertEqual(panel.channel.selected_index,0)
            tab(panel.channel,1)
            press(panel.tools[1][1])
            press(panel.apply)
        for app in (pythonista,single):
            with patch.dict(sys.modules,dict(ui=fake_ui(interact))):
                draft = app._MixDraft(opts,self.photo.size,[(5,7)])
                changed = app._finish_show(self.views,draft)
            self.assertEqual(changed['advanced'],dict(psf_scale=125,blend='screen',stars_opacity=99))
        self.assertEqual(opts['advanced']['star_size'],92)

    def test_numeric_validation_and_explicit_activation(self):
        def run(steps,confirm=1):
            values = iter(['x','999','71'])
            steps = iter(steps)
            def choose(title,items):
                result = next(steps)
                self.assertIn(result,items)
                return result
            def present(label,fn,*args,**kwargs):
                return fn(*args,**kwargs)
            with patch.dict(sys.modules,dict(console=SimpleNamespace(input_alert=lambda *a:next(values),
                                                       alert=lambda *a,**kw:confirm))):
                return advanced_panel.advanced_menu(dict(self.opts,deconvolution=False),choose,present,
                                                    pythonista._IOSCancelled)
        steps=['Deconvoluzione']+['Scala PSF   100%','Inserisci valore…']*3+['Indietro']
        self.assertIsNone(run(steps+['Annulla']))
        for answer in (1,2):
            changed = run(steps+['Applica'],answer)
            self.assertEqual(changed['advanced'],{'psf_scale':71})
            self.assertEqual(changed['deconvolution'],answer==2)

    def test_no_graphics_or_failed_preview(self):
        for attempted in (False,True):
            steps=iter(['Fusione · Addizione','Scherma','Stelle · Profilo','Diametro   100%',
                        '-10   →   90%','Indietro','Applica'])
            def choose(title,items):
                result = next(steps)
                self.assertIn(result,items)
                return result
            progress=pythonista._IOSRenderProgress()
            progress.tried_layers=attempted
            render = (self.photo,self.photo,self.photo,(),{})
            with patch.dict(sys.modules,dict(ui=None,console=SimpleNamespace())), \
                    patch.object(pythonista,'_IOS_SETTLE',0),patch.object(pythonista,'_ios_choice',choose):
                opts = pythonista._ios_layers_editor(render,progress,self.opts,False)
            self.assertEqual(opts['advanced'],dict(blend='screen',star_size=90))

    def test_session_global_then_layers_and_mixer(self):
        nav = test_navigation.Navigation()
        nav.setUp()
        self.addCleanup(nav.doCleanups)
        sequence=[]
        def run(p):
            sequence.append(p.name)
            if p.name=='Rifinitura':
                press(p.tools[1][3])
            elif p.name=='Stelle e diffuso':
                if sequence.count(p.name)==1:
                    press(p.tools[1][1])
                else:
                    self.assertIn('99%',p.tools[1][0].text)
                    tab(p.channel,1)
            elif p.name=='Toni · Diffuso':
                self.assertEqual(len(p.tabs.segments),2)
                press(p.tools[1][3])
            else:
                tab(p.tabs,1)
                tab(p.channel,3)
                press(p.tools[0][3])
            press(p.apply)
        steps=['File','Delicato','Automatico',single._IOS_FINISH,single._IOS_MIX,
               single._IOS_TONES,'Diffuso',single._IOS_TONES,'Stelle',single._IOS_MIX,
               single._IOS_ADVANCED,'Rumore e veli deboli','Protezione nebulosità debole   0%',
               '+10   →   10%','Indietro','Applica',single._IOS_PRESETS,'Indietro',
               'Scegli prodotti da salvare',test_navigation.SAVE]
        with patch.dict(sys.modules,dict(ui=fake_ui(run))):
            _,_,inputs = nav._flow(steps,[nav.file],forms=[dict(layers=True)],app=single)
        self.assertEqual(len(inputs),1)
        self.assertEqual(sequence,['Rifinitura','Stelle e diffuso','Toni · Diffuso',
                                   'Toni · Stelle','Stelle e diffuso'])
        job,record=nav._record()
        opt=record['opzioni']
        self.assertEqual(opt['advanced'],dict(preserve_faint=10,stars_opacity=99,blend='screen'))
        self.assertEqual(opt['finish']['gamma'],1.01)
        self.assertEqual(opt['diffuse_finish']['gamma'],1.01)
        self.assertEqual(opt['stars_finish']['blue'][0],33)
        data,info=api.load_frame(nav.file)
        rebuilt=api.process_frame(data,info,opt,progress=lambda message:None)
        for key,image in zip(['finale','senza_stelle','stelle_ridotte'],rebuilt[:3]):
            with Image.open(next(job.glob('*_'+key+'.png'))) as saved:
                self.assertEqual(image.tobytes(),saved.tobytes())

    def test_neutral_inputs_on_reopen_and_cancel(self):
        arr=_scene()
        info=dict(format='PNG',bits=8,linear=False)
        opts=dict(self.opts,finish={'gamma':1.5})
        raw=api.process_frame(arr,info,self.opts,progress=lambda s:None)
        for controls in ({},{'advanced':{'stars_opacity':0}},{'diffuse_finish':{'gamma':1.6}}):
            progress=pythonista._IOSRenderProgress()
            progress.capture_raw=True
            options=dict(opts,**controls)
            with patch.object(pythonista,'_ios_progress',lambda msg:None):
                render=api.process_frame(arr,info,options,progress=progress)
            self.assertIsNotNone(progress.layers)
            for layer,expected in zip(progress.layers,raw[1:3]):
                diff=np.abs(np.asarray(layer[1],dtype='f')-np.asarray(api.finish_views(expected)[1]))
                self.assertLessEqual(diff.max(),1)
            with patch.dict(sys.modules,dict(ui=fake_ui(lambda p:press(p.cancel)))), \
                 patch.object(pythonista,'_IOS_SETTLE',0):
                self.assertIsNone(pythonista._ios_layers_editor(render,progress,options,False))

    def test_stage_sliders(self):
        def interact(p):
            self.assertTrue(p.channel.hidden)
            first = p.photo.image.tobytes()
            press(p.tools[0][3])
            self.assertEqual(p.photo.image.tobytes(),first)
            press(p.toggle)
            self.assertNotEqual(p.photo.image.tobytes(),first)
            tab(p.tabs,1)
            self.assertFalse(p.channel.hidden)
            tab(p.channel,1)
            press(p.tools[0][3])
            tab(p.tabs,2)
            press(p.tools[0][3])
            tab(p.tabs,3)
            self.assertTrue(p.channel.hidden)
            self.assertTrue(p.tools[1][0].hidden)
            press(p.reset)
            press(p.tools[0][1])
            tab(p.tabs,0)
            press(p.tools[2][3])
            press(p.apply)
        for app in [single,pythonista]:
            opts=dict(self.opts,advanced=dict(star_size=80,ring_guard=22,blend='screen'))
            render=(self.photo,self.views[0][0],self.views[1][0],(),{})
            with patch.dict(sys.modules,dict(ui=fake_ui(interact),console=SimpleNamespace())), \
                    patch.object(app,'_IOS_SETTLE',0):
                changed=app.advanced_menu(opts,lambda title,items:items[0],None,app._IOSCancelled,
                                          sliders=lambda opt:app._ios_stage_sliders(render,opt))
            self.assertEqual(changed['advanced'],dict(star_size=80,blend='screen',star_threshold=99,
                                                      sky_denoise=1))
            self.assertEqual(opts['advanced']['ring_guard'],22)

    def test_demo_recipes_match_examples(self):
        import json
        from pathlib import Path
        path=Path(__file__).resolve().parents[1]/'esempio_250'/'comparison.json'
        cases=json.loads(path.read_text(encoding='utf-8'))['immagini']
        self.assertEqual(len(cases),4)
        for item in cases:
            target=item['campo']
            opts=item['opzioni_auto']
            expected=dict(opts,**item['modifiche'])
            actual=api.example_settings(dict(opts,finish={'gamma':1.2}),target)
            self.assertEqual(actual,expected)
            actual['diffuse_finish']['rgb'][0]=11
            self.assertEqual(api.example_settings(opts,target),expected)
            self.assertEqual(single.example_settings(opts,target),expected)
            with patch.dict(sys.modules,dict(console=SimpleNamespace(alert=lambda *a,**kw:2))):
                def menu(title,items):
                    if title=='Preset personali':
                        return 'Esempi 2.5.0'
                    return next(label for label in items if label.startswith(target+' ·'))
                changed=single.presets_menu(opts,{},menu,lambda title,fn,*a,**kw:fn(*a,**kw),single._IOSCancelled)
                self.assertEqual(changed,expected)
