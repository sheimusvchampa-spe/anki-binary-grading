"""Unit tests and simulated reviewer integration (no Anki collection)."""
import importlib.util
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from functools import partial
import unittest

ROOT = Path(__file__).resolve().parent
pkg = ModuleType('anki_binary_grading'); pkg.__path__ = [str(ROOT)]
sys.modules[pkg.__name__] = pkg

def fake(name, **values):
    m = ModuleType(name); m.__dict__.update(values); sys.modules[name] = m
    return m

class Bottom:
    def __init__(self, reviewer): self.reviewer = reviewer

class Web:
    def __init__(self): self.callbacks = []
    def evalWithCallback(self, js, callback): self.callbacks.append(callback)
    def reply(self, result): self.callbacks.pop(0)(result)

class Reviewer:
    def __init__(self):
        self.card = object(); self.state = 'question'; self.typeCorrect = 'nous sommes'
        self.auto_advance_enabled = False; self.web = Web(); self._refresh_needed = None
        self._states_mutated = True; self.ratings = []; self.native_captures = 0
    def _getTypedAnswer(self): self.native_captures += 1
    def _onTypedAnswer(self, value):
        self.state = 'answer'
        self.answer = rev.render_comparison('<code id=typeans>native diff</code>', self.typeCorrect, value, 'Field')
        self.answer = rev.card_will_show(self.answer, self.card, 'reviewAnswer')
    def _answerCard(self, ease): self.ratings.append(ease); self.state = 'transition'
    def _answerButtons(self): return 'native buttons'
    def toggle_auto_advance(self): self.auto_advance_enabled = not self.auto_advance_enabled
    def onEnterKey(self): self.native_captures += 1

mw = SimpleNamespace(state='review', reviewer=None, col=SimpleNamespace(compare_answer=lambda *a:'<code id=typeans>nous sommes</code>'))
fake('aqt', mw=mw, gui_hooks=SimpleNamespace())
fake('aqt.reviewer', ReviewerBottomBar=Bottom)
fake('aqt.utils', tooltip=lambda *_: None)
fake('anki_binary_grading.settings', get_config=lambda: {'enabled': True,'ignore_initial_case':True}, selected=lambda *_:True)
from anki_binary_grading import grading, reviewer as rev

class Grading(unittest.TestCase):
    def test_approved_examples(self):
        for expected, actual, correct in [
            ('nous sommes','nous sommes',True),('nous sommes','Nous sommes',True),
            ('nous sommes','nous Sommes',False),('nous sommes','NOUS SOMMES',False),
            ('nous sommes','nous somes',False),('nous sommes','noussommes',False),
            ('nous sommes','nous  sommes',False),('être','Être',True),('être','etre',False),
            ("j'aime",'jaime',False),("j'aime",'j’aime',False),('peut-être','peut être',False),
            ('bonjour','bonjour.',False),('bonjour','  bonjour  ',True),('être','e\u0302tre',True),
            ('bonjour','',False),('bonjour','   ',False),('','',False),('«Bonjour»','«bonjour»',True),
            ('a  b','a b',False),('a b','a\u00a0b',False),('cœur','coeur',False),('a','A',True)]:
            with self.subTest(expected=expected, actual=actual):
                self.assertEqual(grading.is_correct(expected, actual), correct)
    def test_case_toggle(self):
        self.assertFalse(grading.is_correct('être','Être',False))
        self.assertTrue(grading.is_correct('être','être',False))

class Integration(unittest.TestCase):
    def setUp(self):
        rev.reset(); mw.state='review'; self.r=mw.reviewer=Reviewer(); rev.setup_reviewer(self.r)
        self.question=rev.card_will_show('<input type=text id=typeans>',self.r.card,'reviewQuestion')
        self.s=rev.session
        self.assertIsNotNone(self.s)
    def submit(self,value):
        self.assertEqual(rev.bridge((False,None),'ans',self.r),(True,None))
        self.r.web.reply({'value':value})
    def test_correct_and_duplicate(self):
        self.submit('Nous sommes'); self.assertIn(rev.ANSWER_ATTR,self.r.answer); self.assertIn('Respuesta correcta',self.r._answerButtons()); self.assertNotIn('Respuesta correcta',self.r.answer)
        self.assertIn('Continuar',self.r._answerButtons()); self.assertEqual(self.r.ratings,[])
        rev.confirm(self.s); rev.confirm(self.s); self.r.web.reply(True)
        rev.confirm(self.s); self.assertEqual(self.r.ratings,[3])
    def test_wrong_and_empty(self):
        self.submit(''); self.assertIn(rev.ANSWER_ATTR,self.r.answer); self.assertIn('Respuesta incorrecta',self.r._answerButtons()); self.assertNotIn('Respuesta incorrecta',self.r.answer)
        self.assertIn('native diff',self.r.answer); self.assertEqual(self.r.ratings,[])
        rev.confirm(self.s); self.r.web.reply(True); self.assertEqual(self.r.ratings,[1])
    def test_capture_failure(self):
        rev.reveal(self.s); self.r.web.reply(None)
        self.assertIsNone(rev.session); self.assertEqual(self.r.native_captures,1); self.assertEqual(self.r.ratings,[])
    def test_stale_capture(self):
        rev.reveal(self.s); self.r.card=object(); self.r.web.reply({'value':'nous sommes'})
        self.assertEqual(self.r.state,'question'); self.assertEqual(self.r.ratings,[])
    def test_stale_confirmation(self):
        self.submit('nous sommes'); rev.confirm(self.s); rev.reset(); self.r.web.reply(True)
        self.assertEqual(self.r.ratings,[])
    def test_stale_button(self):
        self.submit('nous sommes'); rev.bridge((False,None),rev.PREFIX+'stale',Bottom(self.r)); self.assertEqual(self.r.web.callbacks,[])
    def test_external_direct(self):
        self.r._onTypedAnswer('wrong'); self.assertEqual(self.r.answer,'<code id=typeans>native diff</code>')
        self.assertEqual(self.r._answerButtons(),'native buttons'); self.r._answerCard(4); self.assertEqual(self.r.ratings,[4])
    def test_shortcuts(self):
        keys=[('1',partial(self.r._answerCard,1)),(' ',self.r.onEnterKey),('Enter',self.r.onEnterKey)]
        rev.shortcuts('review',keys); keys[2][1](); self.r.web.reply({'value':'nous sommes'})
        keys[0][1](); keys[1][1](); self.assertEqual(self.r.ratings,[])
        keys[2][1](); self.r.web.reply(True); self.assertEqual(self.r.ratings,[3])
    def test_not_visible(self):
        self.submit('nous sommes'); rev.confirm(self.s); self.r.web.reply(False)
        self.assertEqual(self.r.ratings,[]); self.assertEqual(self.s.phase,'ready')
    def test_auto_advance_blocked(self):
        self.r.toggle_auto_advance(); self.assertFalse(self.r.auto_advance_enabled)
    def test_no_typed_field(self):
        rev.card_will_show('no input',self.r.card,'reviewQuestion'); self.assertIsNone(rev.session)
        self.assertEqual(self.r._answerButtons(),'native buttons')
    def test_native_comparison_unchanged_except_marker(self):
        self.submit('wrong')
        self.assertEqual(self.r.answer, '<code id=typeans '+rev.ANSWER_ATTR+'="'+self.s.token+'">native diff</code>')
    def test_missing_comparison_marker_falls_back(self):
        self.s.phase='revealing'; self.s.provided='wrong'; self.s.ease=1; self.r.state='answer'
        self.assertEqual(rev.render_comparison('custom comparison',self.s.raw_expected,'wrong','Field'),'custom comparison')
        self.assertEqual(rev.card_will_show('custom comparison',self.r.card,'reviewAnswer'),'custom comparison')
        self.assertIsNone(rev.session); self.assertEqual(self.r._answerButtons(),'native buttons')
    def test_operation_invalidates(self):
        self.submit('nous sommes'); rev.confirm(self.s)
        rev.operation(SimpleNamespace(study_queues=True,note_text=False),None); self.r.web.reply(True)
        self.assertEqual(self.r.ratings,[])

if __name__=='__main__': unittest.main()
