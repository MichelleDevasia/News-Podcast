"""Regression checks for the reported story-generation interruption; no live keys/HTTP."""
import json
import os
import random
from audio_studio.grounding import required_attributions,attribution_present,source_contains
from audio_studio.utils import clean_text,read_json
from audio_studio import llm_providers as providers,script_gen as scripts
from audio_studio.tests.test_pipeline import OfflineCase,FakeTransport,FakeLLM,STORY,brief_for,response

class GenerationDiagnosticsTests(OfflineCase):
 def test_roles_promotions_and_initials(self):
  text="State president B Prema said the protest ended. Principal advisor GC Chandrasekhar assured workers. Deputy Chief Minister D K Shivakumar announced a meeting. Budget Advisor Chief Minister. Follow The New Indian Express channel on WhatsApp Download the TNIE app to stay with us and follow the latest Bengaluru: Workers returned."
  self.assertEqual(required_attributions({'body_text':text}),['B Prema','D K Shivakumar','GC Chandrasekhar'])
  self.assertTrue(attribution_present('B Prema','Prema B said workers returned.'))
  self.assertTrue(attribution_present('GC Chandrasekhar','G C Chandrasekhar assured workers.'))
  self.assertTrue(attribution_present('D K Shivakumar','DK Shivakumar announced a meeting.'))
 def test_weekday_places_and_social_platform_are_not_people(self):
  text='Prime Minister Narendra Modi Sunday announced compensation near K.R. Mills. He posted on X. Nine devotees were hurt. The VC Farm hosted a meeting.'
  self.assertEqual(required_attributions({'body_text':text}),['Narendra Modi'])
 def test_creative_people_and_tracker_are_preserved(self):
  text="Mohanlal's latest film was directed by Tharun Moorthy, according to tracker Sacnilk."
  self.assertEqual(required_attributions({'body_text':text}),['Mohanlal','Sacnilk','Tharun Moorthy'])
 def test_typography_only_evidence_matching(self):
  self.assertTrue(source_contains("Workers' pay was Rs 12,500 - after talks.","Workers\u2019 pay was Rs 12500 \u2014 after talks."))
  self.assertFalse(source_contains('Workers pay was Rs 13000','Workers pay was Rs 12500'))
  self.assertFalse(source_contains('Workers returned after talks','Workers returned home after talks'))
  self.assertFalse(source_contains('talks after workers returned','Workers returned after talks'))
 def test_promotion_cleanup_keeps_report(self):
  text='Follow The New Indian Express channel on WhatsApp Download the TNIE app to stay with us and follow the latest Bengaluru: Workers returned after talks.'
  self.assertEqual(clean_text(text),'Bengaluru: Workers returned after talks.')
 def test_401_stops_futile_same_key_model_fallback_and_is_safe(self):
  os.environ['GROQ_API_KEY']='fixture-only'
  settings=self.settings();settings.provider_order=('groq','cloudflare','openrouter');settings.groq_fallback_models=('openai/gpt-oss-20b',)
  transport=FakeTransport([providers.HttpFailure(401,headers={'Authorization':'fixture-never-export'})])
  client=providers.LLMProviders(settings,transport,self.ledger())
  with self.assertRaises(providers.ProviderError) as caught:client.chat_json('system','user')
  self.assertEqual(len(transport.calls),1)
  diagnostic=scripts.failure_diagnostic(caught.exception,'fact brief')
  self.assertEqual(diagnostic['reason_code'],'credentials_rejected')
  self.assertEqual(diagnostic['providers'][0]['http_status'],401)
  self.assertEqual(diagnostic['providers'][1]['reason_code'],'not_configured')
  self.assertNotIn('fixture',json.dumps(diagnostic))
  self.assertNotIn('Authorization',json.dumps(diagnostic))
 def test_untrusted_validation_text_is_not_exposed(self):
  diagnostic=scripts.failure_diagnostic(scripts.ScriptValidationError('A named source attribution was omitted: fixture-secret'),'fact brief')
  self.assertEqual(diagnostic['reason_code'],'missing_attribution')
  self.assertNotIn('fixture-secret',json.dumps(diagnostic))
 def test_failed_fact_draft_and_reason_are_checkpointed(self):
  brief=brief_for();brief['fact_evidence'][0]='This is absent from the article.'
  with self.assertRaises(scripts.StoryGenerationError) as caught:
   scripts.process_story(FakeLLM([brief,brief]),STORY,1,1,self.settings(),random.Random(1))
  self.assertEqual(caught.exception.diagnostic['reason_code'],'evidence_mismatch')
  files=list(self.settings().cache_dir.glob('*.brief-draft.json'))
  self.assertEqual(len(files),1)
  self.assertEqual(read_json(files[0])['brief'],brief)
  diagnostic=read_json(next(self.settings().cache_dir.glob('*.failure.json')))
  self.assertEqual(diagnostic['reason_code'],'evidence_mismatch')
