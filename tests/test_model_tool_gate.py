import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('model_tool_gate', ROOT/'scripts/qualify_model_tools.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class ModelToolGateTests(unittest.TestCase):
    def fixture(self):
        f=json.loads((ROOT/'tests/fixtures/model_eval/prompts.json').read_text())
        return {'results':[{'id':c['id'],'pass':True,'error':None,'tool_calls':{'0':{}} if i<20 else {},'finish_reasons':['tool_calls'] if i<20 else ['stop']} for i,c in enumerate(f['cases']+f['negative_cases'])]}
    def test_threshold_caps_missing_and_unintended_chat_calls_fail(self):
        s=self.fixture();self.assertTrue(module.gate(s))
        for i in range(2):s['results'][i]['pass']=False
        self.assertTrue(module.gate(s));s['results'][2]['pass']=False;self.assertFalse(module.gate(s))
        for change in ('cap','missing','duplicate','chat_call','unsupported_call','error','unterminated'):
            s=self.fixture()
            if change=='cap':s['results'][0]['finish_reasons']=['length']
            if change=='missing':s['results'].pop()
            if change=='duplicate':s['results'][1]['id']=s['results'][0]['id']
            if change=='chat_call':s['results'][20]['tool_calls']={'0':{}}
            if change=='unsupported_call':s['results'][25]['tool_calls']={'0':{}}
            if change=='error':s['results'][0]['error']='blocked'
            if change=='unterminated':s['results'][0]['finish_reasons']=[]
            self.assertFalse(module.gate(s),change)
    def test_four_b_needs_three_additional_correct_cases(self):
        models=[dict(self.fixture(),model=n) for n in module.MODELS]
        small=models[2];big=models[1]
        for r in small['results'][:2]:r['pass']=False
        self.assertEqual(module.selection(models)['selected'],'Qwen3-1.7B')
        small['results'][2]['pass']=False
        self.assertEqual(module.selection(models)['selected'],'Qwen3-4B-Instruct-2507')
        self.assertFalse(module.selection(models)['daily_enable'])
    def test_measured_final_results_meet_the_recorded_rule(self):
        results=json.loads((ROOT/'tests/fixtures/model_eval/results-aarch64.json').read_text())
        decision=module.selection(results)
        self.assertEqual(decision['selected'],'Qwen3-1.7B')
        self.assertTrue(decision['daily_enable'])
