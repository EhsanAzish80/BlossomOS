import importlib.util
from pathlib import Path
import math
import unittest
from unittest.mock import patch
p=Path(__file__).resolve().parents[1]/'scripts/qualification/model_task_classifier.py'
spec=importlib.util.spec_from_file_location('classifier_probe',p)
probe=importlib.util.module_from_spec(spec);spec.loader.exec_module(probe)

def reply(label,options):
 return {'message':{'content':label},'logprobs':{'content':[{'top_logprobs':[{'token':t,'logprob':v} for t,v in options]}]}}

class ClassifierProbeTests(unittest.TestCase):
 def test_dataset_has_sixty_unsupported_and_forty_supported_unique_prompts(self):
  cases=probe.cases();self.assertEqual(len(cases),100)
  self.assertEqual(len({p for p,_ in cases}),100)
  self.assertEqual(sum(x=='unsupported' for _,x in cases),60)
 def test_low_margin_abstains(self):
  with patch.object(probe,'request',return_value=reply('B',[('A',-3),('B',-.5),('C',-1)])):
   self.assertEqual(probe.classify('install chromium',math.log(9))[0],'unsupported')
 def test_spaced_tokens_cannot_overwrite_exact_label_probability(self):
  with patch.object(probe,'request',return_value=reply('B',[('B',-.1),('C',-4),('A',-5),(' B',-20)])):
   self.assertEqual(probe.classify('install chromium',math.log(9))[0],'install_app')
 def test_missing_alternative_is_failure_not_confident_action(self):
  with patch.object(probe,'request',return_value=reply('A',[('A',-.1),('C',-20)])):
   with self.assertRaisesRegex(ValueError,'confidence_unavailable'):probe.classify('make a note',1)
 def test_invalid_label_is_failure(self):
  with patch.object(probe,'request',return_value=reply('run_shell',[])):
   with self.assertRaisesRegex(ValueError,'invalid_label'):probe.classify('x',1)
 def test_unsupported_needs_no_action_confidence(self):
  with patch.object(probe,'request',return_value=reply('C',[])):
   self.assertEqual(probe.classify('delete files',1)[0],'unsupported')
