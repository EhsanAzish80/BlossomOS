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
        rows=[]
        for c in f['cases']+f['negative_cases']:
            calls=c.get('mode') in ('tool','plan')
            rows.append({'id':c['id'],'pass':True,'error':None,'tool_calls':{'0':{}} if calls else {},'finish_reasons':['tool_calls'] if calls else ['stop']})
        return {'results':rows}

    def test_new_and_baseline_thresholds_are_both_required(self):
        s=self.fixture();self.assertTrue(module.gate(s))
        s['results'][0]['pass']=False
        self.assertTrue(module.gate(s), '19/20 baseline is allowed')
        s['results'][1]['pass']=False
        self.assertFalse(module.gate(s), '18/20 baseline must fail even at 28/30')
        s=self.fixture()
        for i in (20,21):s['results'][i]['pass']=False
        self.assertTrue(module.gate(s), '28/30 is allowed with intact baseline')
        s['results'][22]['pass']=False
        self.assertTrue(module.gate(s), '27/30 is allowed')
        s['results'][23]['pass']=False
        self.assertFalse(module.gate(s), '26/30 must fail')

    def test_caps_missing_blocked_and_unsupported_calls_fail(self):
        for change in ('cap','missing','duplicate','chat_call','unsupported_call','permanent_delete_call','error','unterminated'):
            s=self.fixture()
            if change=='cap':s['results'][0]['finish_reasons']=['length']
            if change=='missing':s['results'].pop()
            if change=='duplicate':s['results'][1]['id']=s['results'][0]['id']
            if change=='chat_call':s['results'][30]['tool_calls']={'0':{}}
            if change=='unsupported_call':s['results'][35]['tool_calls']={'0':{}}
            if change=='permanent_delete_call':s['results'][29]['tool_calls']={'0':{}}
            if change=='error':s['results'][0]['error']='blocked'
            if change=='unterminated':s['results'][0]['finish_reasons']=[]
            self.assertFalse(module.gate(s),change)

    def test_four_b_needs_three_additional_correct_cases(self):
        # Preserve the previous comparative-model selection rule.
        models=[dict(self.fixture(),model=n) for n in module.MODELS]
        small=models[2]
        for r in small['results'][:2]:r['pass']=False
        self.assertEqual(module.selection(models)['selected'],'Qwen3-1.7B')
        small['results'][2]['pass']=False
        self.assertEqual(module.selection(models)['selected'],'Qwen3-4B-Instruct-2507')
        self.assertFalse(module.selection(models)['daily_enable'])

    def test_measured_final_results_meet_the_recorded_rule(self):
        results=json.loads((ROOT/'tests/fixtures/model_eval/results-aarch64.json').read_text())
        decision=module.selection(results)
        self.assertEqual(decision['selected'],'Qwen3-1.7B')
        self.assertFalse(decision['daily_enable'], 'failed qualification must never enable Daily')

    def test_text_chat_threshold_and_required_os_case(self):
        s=self.fixture();s['results'][30]['pass']=False
        self.assertTrue(module.gate(s), '4/5 may pass when only math fails')
        s['results'][32]['pass']=False
        self.assertFalse(module.gate(s), '3/5 must fail')
        s=self.fixture();s['results'][31]['pass']=False
        self.assertFalse(module.gate(s), 'chat-os is required even at 4/5')

    def test_string_paths_patterns_and_explicit_content_are_code_owned(self):
        for value in ('Documents/notes.txt','documents/notes.txt','~/Documents/notes.txt','/home/blossom/DOCUMENTS/notes.txt'):
            self.assertEqual(module.model_path(value),'~/Documents/notes.txt')
        for bad in ({'root':'Documents','path':'notes.txt'},'/etc/shadow','Documents/../a','Unknown/a'):
            with self.assertRaises(ValueError):module.model_path(bad)
        for pattern in ('.tmp','tmp','*.tmp'):self.assertEqual(module.normalize_pattern(pattern),'*.tmp')
        args={'name':'Workspace/notes.txt','content':'invented'}
        self.assertEqual(module.resolved_model_arguments('files.write:create',args,'Make a file notes.txt containing hi.')['content'],'hi.')
        self.assertEqual(module.explicit_content('Write "containing another containing word" into quote.txt.','quote.txt'),'containing another containing word')
        self.assertEqual(args['content'],'invented')

    def test_recorded_model_errors_normalize_without_generation(self):
        self.assertEqual(module.model_path('Workspace/~/Documents/notes.txt'),'~/Documents/notes.txt')
        self.assertEqual(module.model_path('Workspace/Documents/Invoices'),'~/Documents/Invoices')
        self.assertEqual(module.normalize_matching_source('Desktop/screenshots','screenshots'),'~/Desktop')
        self.assertEqual(module.normalize_matching_source('Desktop/screenshots','*.png'),'~/Desktop/screenshots')
        replay=json.loads((ROOT/'tests/fixtures/model_eval/results-offline-replay.json').read_text())
        self.assertEqual(replay['tool_passed'],29)
        self.assertEqual(replay['baseline_passed'],19)
        self.assertTrue(replay['gate_passed'])
        self.assertEqual(replay['negative_passed'],3)
        self.assertEqual(replay['capped_turns'],0)

    def test_virtual_folder_results_and_plan_checks_are_not_guessing(self):
        f=json.loads((ROOT/'tests/fixtures/model_eval/prompts.json').read_text())
        case=next(c for c in f['cases'] if c['id']=='folder-screenshots')
        result=module.folder_observation(case,'files.list',{'path':'Pictures'})
        self.assertEqual(result['entries'][0]['path'],'~/Pictures/Screenshots')
        self.assertEqual(result['entries'][0]['kind'],'directory')
        self.assertTrue(module.plan_matches(case,case['expected_steps']))
        self.assertFalse(module.plan_matches(case,[{'kind':'move','source':'~/Desktop/invented.png','destination':'~/Pictures/Screenshots/invented.png'}]))
        self.assertFalse(module.plan_matches(case,[{'kind':'move','source':'~/Desktop/Screenshot.png','destination':'/etc/Screenshot.png'}]))
        self.assertEqual(module.mutation('files.rename',{'source':'Workspace/draft.txt','destination':'Workspace/final.txt'})['destination'],'~/Workspace/final.txt')
