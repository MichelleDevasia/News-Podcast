"""Credential loading tests use fixture strings only, never repository .env files."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from audio_studio.start_backend import load_local_key,main

class LocalEnvTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory(prefix='audio env test ')
  self.path=Path(self.temp.name)/'fixture.txt'
 def tearDown(self):self.temp.cleanup()
 def test_missing_file(self):self.assertFalse(load_local_key(self.path,{}))
 def test_empty_key(self):
  self.path.write_text('# comment\nGROQ_API_KEY=\n',encoding='utf-8')
  self.assertFalse(load_local_key(self.path,{}))
 def test_whitespace_quotes_and_bom(self):
  self.path.write_text(' GROQ_API_KEY = " fixture-value "\n',encoding='utf-8-sig')
  env={};self.assertTrue(load_local_key(self.path,env));self.assertEqual(env['GROQ_API_KEY'],'fixture-value')
 def test_only_audio_key_is_loaded(self):
  self.path.write_text('NEWS_KEY=fixture-news\nOTHER_SETTING=fixture\nGROQ_API_KEY=fixture-audio\n',encoding='utf-8')
  env={};load_local_key(self.path,env);self.assertEqual(env,{'GROQ_API_KEY':'fixture-audio'})
 def test_environment_precedence_without_file_access(self):
  env={'GROQ_API_KEY':'fixture-process'}
  with patch.object(Path,'read_text',side_effect=AssertionError('Should not read file')):
   self.assertTrue(load_local_key(self.path,env))
  self.assertEqual(env['GROQ_API_KEY'],'fixture-process')
 def test_no_shell_evaluation(self):
  self.path.write_text('GROQ_API_KEY=$(fixture)\n',encoding='utf-8')
  env={};load_local_key(self.path,env);self.assertEqual(env['GROQ_API_KEY'],'$(fixture)')
 def test_main_does_not_prompt_when_configured(self):
  with patch('audio_studio.start_backend.load_local_key',return_value=True),patch('audio_studio.start_backend.getpass.getpass',side_effect=AssertionError('Unexpected prompt')),patch('audio_studio.start_backend.subprocess.run') as run,patch('builtins.print'):
   run.return_value.returncode=0;self.assertEqual(main(),0)
   self.assertIsInstance(run.call_args.args[0],list)
   self.assertNotIn('shell',run.call_args.kwargs)
