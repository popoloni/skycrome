"""Drive the same Pythonista buttons, sliders and navigation on a desktop."""
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image
import numpy as np
from cielo import api
from cielo.ui import finish_panel, pythonista
from tests import test_navigation
from tests.test_processing import _scene
import Skycrome_v2_5_0 as single


class _Widget:
    def __init__(self):
        self.subviews = []
        self.on_screen = False
        self.hidden = False

    def add_subview(self, child):
        self.subviews.append(child)

    def close(self):
        self.on_screen = False

    @property
    def width(self):
        return self.frame[2]

    @property
    def height(self):
        return self.frame[3]


def fake_ui(interact):
    class Window(_Widget):
        def add_subview(self, child):
            if not hasattr(self,'subviews'):
                self.subviews = []
            super().add_subview(child)

        def present(self,style,**kwargs):
            self.on_screen = True
            self.layout()

        def wait_modal(self):
            interact(self)
            assert not self.on_screen

    def native(buffer,scale):
        with Image.open(io.BytesIO(buffer)) as img:
            assert img.format == 'PNG'
            return img.copy()

    return SimpleNamespace(View=Window,Slider=_Widget,SegmentedControl=_Widget,Button=_Widget,
                           ScrollView=_Widget,Label=_Widget,ImageView=_Widget,
                           Image=SimpleNamespace(from_data=native),CONTENT_SCALE_TO_FILL=1,
                           CONTENT_SCALE_ASPECT_FIT=2)


def press(btn):
    btn.action(btn)


def tab(control,index):
    control.selected_index = index
    press(control)


class FinishPanelTests(unittest.TestCase):
    def setUp(self):
        self.photo = Image.fromarray(np.rint(_scene()*255.).astype('uint8'))
        self.views = api.finish_views(self.photo)
        self.opts = api.standard_profiles(False)['Nebulosa intensa']

    def test_graphic_draft(self):
        def run(p):
            first = p.photo.image.tobytes()
            self.assertEqual(p.plot.image.mode,'RGB')
            for size in [(320,474),(390,761),(844,322),(1112,746),(768,962)]:
                p.frame = (0,0,*size)
                p.layout()
                for v in p.subviews:
                    x,y,w,h = v.frame
                    self.assertTrue(min(x,y,w,h)>=0 and x+w<=p.width+.1 and y+h<=p.height+.1)
                self.assertGreaterEqual(p.canvas.content_size[1],p.message.frame[1]+p.message.height)
            press(p.tools[3][3])
            bar = p.tools[1][2]
            bar.value = (106-50)/150
            press(bar)
            after = p.photo.image.tobytes()
            self.assertNotEqual(first,after)
            press(p.toggle)
            self.assertEqual(first,p.photo.image.tobytes())
            press(p.toggle)
            self.assertEqual(after,p.photo.image.tobytes())
            press(p.zoom)
            self.assertEqual(p.photo.image.size,self.views[1].size)
            tab(p.tabs,1)
            press(p.tools[0][3])
            for i in [1,2,3]:
                tab(p.channel,i)
                last = p.tools[i][2]
                last.value = 0.
                press(last)
            tab(p.tabs,2)
            self.assertTrue(p.plot.hidden)
            self.assertTrue(p.tools[1][2].hidden)
            amount = p.tools[0][2]
            amount.value = .90
            press(amount)
            self.assertIn('90%',p.tools[0][0].text)
            self.assertIn('Applica',p.message.text)
            press(p.apply)
        for app in [single,finish_panel]:
            with patch.dict(sys.modules,{'ui':fake_ui(run)}):
                opts = app._finish_show(self.views,app._FinishDraft(self.opts))
            self.assertEqual(opts['noise_amount'],.9)
            self.assertEqual(opts['finish']['contrast'],1)
            self.assertEqual(opts['finish']['gamma'],1.06)
            self.assertEqual(opts['finish']['rgb'][0],33)
            self.assertEqual(opts['finish']['red'][1],33)
            self.assertEqual(opts['finish']['green'][2],65)
            self.assertEqual(opts['finish']['blue'][3],129)
        self.assertNotIn('finish',self.opts)

    def test_cancel_reset_and_hide_irrelevant_denoise(self):
        app = finish_panel
        def run(p):
            press(p.reset)
            self.assertEqual(p.photo.image.tobytes(), self.views[0].tobytes())
            if method == 'close':
                p.close()
            else:
                press(getattr(p,method))
        opts = dict(self.opts,noise_amount=.9,finish={'red':[36,65,123,192]})
        for method in ('close','cancel','apply'):
            with patch.dict(sys.modules, {'ui':fake_ui(run)}):
                changed = app._finish_show(self.views, app._FinishDraft(opts))
            self.assertEqual(changed, self.opts if method == 'apply' else None)
        self.assertEqual(opts['finish'],{'red':[36,65,123,192]})
        stars = api.single_module_options(self.opts,False,'Stelle')
        self.assertFalse(app._FinishDraft(stars).has_noise)

    def test_narrow_level_window_and_curve_limits(self):
        draft = finish_panel._FinishDraft(self.opts)
        draft.set_value('levels',0,255)
        draft.set_value('levels',2,0)
        self.assertEqual(draft.tone['black'],254)
        self.assertEqual(draft.tone['white'],255)
        for page in draft.channels:
            for i in range(4):
                for val in (0,255):
                    draft.set_value(page,i,val)
                    self.assertEqual(draft.tone,api.finish_settings(draft.tone))

    def test_numeric_fallback(self):
        # The panel may be unavailable on older Pythonista installations.
        steps=iter(['Livelli e contrasto','Gamma   1,00','Inserisci valore…','Indietro',
                    'Curva Blu', 'Ingresso 32   →   32','+1   →   33','Indietro',
                    'Riduzione del rumore','Riduzione del rumore   100%','-10   →   90%',
                    'Indietro','Applica'])
        def choose(title, items):
            selected = next(steps)
            self.assertIn(selected,items)
            return selected
        ios = dict(ui=None,console=SimpleNamespace(input_alert=lambda *args: '1,09'))
        with patch.dict(sys.modules,ios),patch.object(pythonista,'_IOS_SETTLE',0), \
                patch.object(pythonista,'_ios_choice',choose):
            changed = pythonista._ios_finish_editor(self.photo,None,self.opts)
        self.assertEqual(changed['noise_amount'],.9)
        self.assertEqual(changed['finish']['gamma'],1.09)
        self.assertEqual(changed['finish']['blue'],[33,64,128,192])

    def test_session_reopens_on_neutral_preview_and_applies_once(self):
        nav = test_navigation.Navigation()
        nav.setUp()
        self.addCleanup(nav.doCleanups)
        initial = []
        def run(p):
            if not initial:
                initial.append(p.photo.image.tobytes())
                press(p.tools[1][3])
            else:
                self.assertNotEqual(initial[0],p.photo.image.tobytes())
                press(p.toggle)
                self.assertEqual(initial[0],p.photo.image.tobytes())
                press(p.tools[1][3])
            press(p.apply)
        steps=['File','Delicato','Automatico',single._IOS_FINISH,'Confronta prima e dopo',
               single._IOS_FINISH,'Scegli prodotti da salvare',test_navigation.SAVE]
        with patch.dict(sys.modules,dict(ui=fake_ui(run))):
            _,previews,inputs = nav._flow(steps,[nav.file],forms=[dict(compare=True,layers=True)],app=single)
        self.assertEqual(len(inputs),1)
        self.assertEqual(len(previews),1)
        job, record = nav._record()
        self.assertEqual(record['opzioni']['finish']['gamma'],1.02)
        self.assertEqual(record['risultati']['finish'],record['opzioni']['finish'])
        data,info = api.load_frame(nav.file)
        rebuilt = api.process_frame(data,info,record['opzioni'],progress=lambda msg:None)
        for key,image in zip(['finale','senza_stelle','stelle_ridotte'],rebuilt[:3]):
            with Image.open(next(job.glob('*_'+key+'.png'))) as saved:
                self.assertEqual(image.tobytes(),saved.tobytes())

    def test_preview_exception_does_not_break_export(self):
        progress=pythonista._IOSRenderProgress()
        with patch.object(pythonista,'finish_views',side_effect=MemoryError):
            progress.before_finish(None)
        self.assertIsNone(progress.previews)
