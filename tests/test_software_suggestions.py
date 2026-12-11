import ast
import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'system/app-installer'))
import software_suggestions as s
from install_plan import Refused
CATALOGUE="""extra/gnome-calculator 51.1-1 (gnome)
    GNOME Scientific calculator
extra/speedcrunch 0.12-4
    A scientific calculator
custom/planted-calculator 1-1
    Not official
extra/libcalc 1-1
    Library
"""
class Suggestions(unittest.TestCase):
 def test_natural_language_and_arguments(self):
  self.assertEqual(s.search_terms('install a calculator for me'),['calculator'])
  self.assertEqual(s.arguments(['--request','a calculator for me']),'a calculator for me')
  for x in ['--yes','calculator; reboot','/tmp/pkg','https://evil','x\ny','x\x00y','x'*257]:
   with self.assertRaises(Refused):s.request_text(x)
  with self.assertRaises(Refused):s.arguments(['--command','reboot'])
 def test_actual_repository_metadata_only_and_installed_status(self):
  rows=s.parse_catalogue(CATALOGUE,{'speedcrunch'})
  self.assertEqual({x.name for x in rows},{'gnome-calculator','speedcrunch','libcalc'})
  self.assertTrue(next(x for x in rows if x.name=='speedcrunch').installed)
 def test_search_is_read_only_and_uses_literal_fixed_arguments(self):
  calls=[]
  def run(args,**kwargs):
   calls.append(args)
   return 'speedcrunch\n' if '-Qq' in args else CATALOGUE
  with patch.object(s,'bounded_command',run):rows=s.discover('a calculator for me')
  self.assertEqual(rows[0].name,'gnome-calculator')
  self.assertEqual(calls[1],['/usr/bin/pacman','--color','never','-Ss','--','calculator'])
  self.assertNotIn('-Sy',sum(calls,[]))
 def test_model_cannot_invent_choices_or_actions(self):
  rows=s.parse_catalogue(CATALOGUE)
  self.assertIn('GNOME Scientific calculator',s.validate_advice('gnome-calculator',rows))
  self.assertIsNone(s.validate_advice('sudo pacman -S invented',rows))
  good={'recommended':['gnome-calculator'],'reason':'A calculator for the GNOME desktop.'}
  self.assertIn('gnome-calculator',s.validate_advice(json.dumps(good),rows))
  for bad in [
   dict(good,recommended=['invented']),dict(good,command='sudo reboot'),
   dict(good,recommended=['gnome-calculator','gnome-calculator']),
   dict(good,reason='x'*321),dict(good,reason='hidden\ncommand'),{'recommended':{},'reason':'x'}]:
   self.assertIsNone(s.validate_advice(json.dumps(bad),rows))
 def test_done_is_only_set_by_verified_outcome(self):
  # Execute the real UI callback with inert widgets, not a mirrored implementation.
  tree=ast.parse((ROOT/'system/app-installer/main.py').read_text())
  klass=next(x for x in tree.body if isinstance(x,ast.ClassDef) and x.name=='Installer')
  method=next(x for x in klass.body if isinstance(x,ast.FunctionDef) and x.name=='verified')
  ns={}
  exec(compile(ast.fix_missing_locations(ast.Module(body=[method],type_ignores=[])),'verified','exec'),ns)
  class Widget:
   def set_text(self,x):self.text=x
   def set_label(self,x):self.label=x
   def set_sensitive(self,x):self.sensitive=x
   def set_visible(self,x):self.visible=x
  class Subject:
   plan=type('Plan',(),{'requested':'gnome-calculator'})()
   install_button=Widget();status=Widget();cancel_button=Widget();entry=Widget();review_button=Widget();open_button=Widget()
   search_generation=0;started=True;completed=False;removing=False
   def record(self,outcome):self.outcome=outcome
   def desktop_app(self):return None
  obj=Subject()
  ns['verified'](obj,None)
  self.assertEqual(obj.cancel_button.label,'Done')
  self.assertTrue(obj.completed)
  self.assertFalse(obj.entry.sensitive)
  self.assertEqual(obj.outcome,'verified')

 def test_catalogue_output_and_time_are_bounded(self):
  with self.assertRaises(Refused):
   s.bounded_command([sys.executable,'-c','print("x"*10000)'],limit=32)
  with self.assertRaises(Refused):
   s.bounded_command([sys.executable,'-c','import time; time.sleep(5)'],timeout=.1)
 def test_stale_model_reply_cannot_replace_a_new_query(self):
  tree=ast.parse((ROOT/'system/app-installer/main.py').read_text())
  klass=next(x for x in tree.body if isinstance(x,ast.ClassDef) and x.name=='Installer')
  method=next(x for x in klass.body if isinstance(x,ast.FunctionDef) and x.name=='show_advice')
  ns={'GLib':type('GLib',(),{'SOURCE_REMOVE':False})}
  exec(compile(ast.fix_missing_locations(ast.Module(body=[method],type_ignores=[])),'advice','exec'),ns)
  class Label:
   text='new query'
   def set_text(self,x):self.text=x
  obj=type('Subject',(),{'search_generation':2,'busy':False,'completed':False,'plan':None,'advice':Label()})()
  ns['show_advice'](obj,1,'stale')
  self.assertEqual(obj.advice.text,'new query')
  ns['show_advice'](obj,2,None)
  self.assertIn('No model recommendation',obj.advice.text)
