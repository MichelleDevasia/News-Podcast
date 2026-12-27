"""Optional arithmetic cannot take down an otherwise source-validated story."""
import copy
import random
from audio_studio import script_gen as scripts
from audio_studio.llm_providers import ProviderError
from audio_studio.utils import atomic_json
from audio_studio.tests.test_pipeline import OfflineCase,FakeLLM,STORY,brief_for,DIALOGUE

class OptionalComparisonTests(OfflineCase):
 def test_bad_units_are_omitted_without_weakening_strict_validator(self):
  brief=brief_for();brief['derived_comparisons'][0]['operands']=['Rs 41.90 crore','Rs 20.85 crore']
  with self.assertRaises(scripts.ScriptValidationError):scripts.validate_brief(brief,STORY)
  result=scripts.prepare_brief(brief,STORY)
  self.assertEqual(result['core_facts'],brief['core_facts'])
  self.assertEqual(result['derived_comparisons'],[])
  self.assertEqual(result['comparison_warnings'][0]['reason_code'],'unsupported_comparison_omitted')
 def test_incompatible_metric_is_still_rejected(self):
  brief=brief_for();brief['derived_comparisons'][0]['metric']='net'
  self.assertEqual(scripts.prepare_brief(brief,STORY)['derived_comparisons'],[])
 def test_valid_python_arithmetic_is_preserved(self):
  result=scripts.prepare_brief(brief_for(),STORY)
  self.assertEqual(result['derived_comparisons'][0]['result'],'21.05')
  self.assertEqual(result['comparison_warnings'],[])
 def test_invalid_core_fact_still_fails(self):
  brief=brief_for();brief['fact_evidence'][0]='Not from this article.'
  with self.assertRaises(scripts.ScriptValidationError):scripts.prepare_brief(brief,STORY)
 def test_mixed_candidates_only_keep_valid_one(self):
  brief=brief_for();brief['derived_comparisons'].extend([None,{'operation':'subtract'},copy.deepcopy(brief['derived_comparisons'][0])])
  brief['derived_comparisons'][-1]['operands']=['999999','20.85']
  result=scripts.prepare_brief(brief,STORY)
  self.assertEqual(len(result['derived_comparisons']),1)
  self.assertEqual(len(result['comparison_warnings']),3)
 def test_failed_draft_reused_without_another_fact_api_call(self):
  settings=self.settings();brief=brief_for();brief['derived_comparisons'][0]['metric']='net'
  with self.assertRaises(scripts.StoryGenerationError):
   scripts.process_story(FakeLLM([brief,ProviderError('fixture interruption')]),STORY,1,1,settings,random.Random(1))
  # Simulate the older interrupted job, where only its raw fact draft was saved.
  next(settings.cache_dir.glob('*.brief.json')).unlink()
  dialogue=copy.deepcopy(DIALOGUE)
  # This recovered draft has no approved D1; replace the derived assertion with sourced wording.
  dialogue[2]['text']="The opening day's worldwide gross was twenty point eight five crore rupees, according to the report. These are worldwide gross figures, separate from domestic net collections. The available figures describe different measurements, so the conversation should identify which total each figure refers to."
  dialogue[2]['fact_refs']=['F1']
  client=FakeLLM([{'turns':dialogue}])
  result=scripts.process_story(client,STORY,1,1,settings,random.Random(1))
  self.assertEqual(len(client.calls),1)
  self.assertEqual(result['brief']['derived_comparisons'],[])
  self.assertTrue(result['brief']['comparison_warnings'])
  self.assertNotIn('D1',{ref for turn in result['turns'] for ref in turn['fact_refs']})
