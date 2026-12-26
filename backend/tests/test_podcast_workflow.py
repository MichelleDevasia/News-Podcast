import json
import os
from pathlib import Path
import shutil
import tempfile
import time
import unittest
import wave
import random
import struct
import threading
from dataclasses import replace
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.core.settings import load_settings
from backend.app.services import conversation as conv, episode_audio as audio, episode_jobs as jobs
from backend.app.services.episode_service import EpisodeRequest
from backend.app.services.speech_config import DURATIONS, LANGUAGE_VOICES


def sample_turns():
    return [conv.Turn(host=h,text=t,sources=[0]) for h,t in zip('ABAB',[
        'Welcome to this report about a new morning bus service. What is changing?',
        'The operator says an extra bus service begins on Monday for passengers.',
        'When can passengers use the service described in this report?',
        'Passengers can use the additional morning service from Monday.'])]


class ConversationTests(unittest.TestCase):
    def setUp(self):
        self.stories=[dict(title='Extra bus service begins on Monday',enriched_context=['The operator adds a morning bus service on Monday.'],source_name='Publisher',url='https://example.org/news')]
        self.packet=conv.evidence_packet(self.stories)

    def test_all_durations_and_languages_validate(self):
        for minutes in DURATIONS:
            for language in LANGUAGE_VOICES:
                with self.subTest(minutes=minutes,language=language):
                    self.assertEqual(EpisodeRequest(minutes=minutes,language=language).minutes,minutes)
        for minutes in (1,7,12,25):
            with self.assertRaises(ValueError):
                EpisodeRequest(target_minutes=minutes)
        with self.assertRaises(ValueError):
            EpisodeRequest(language='fr')

    def test_packet_preserves_selected_evidence_and_scope(self):
        self.stories[0].update(match_scope='india_fallback',match_reason='All India',providers=['exa'])
        packet=conv.evidence_packet(self.stories)
        self.assertEqual(packet[0]['id'],0)
        self.assertEqual(packet[0]['context'],self.stories[0]['enriched_context'][0])
        self.assertEqual(packet[0]['match_scope'],'india_fallback')

    def test_valid_dialogue_has_both_hosts_and_coverage(self):
        self.assertEqual(conv.validate_dialogue(sample_turns(),self.packet,'en',5),sample_turns())

    def test_invalid_indices_repetition_and_figures_are_rejected(self):
        for mutation in ('index','repeat','figure','host','language'):
            turns=sample_turns()
            if mutation=='index':turns[1].sources=[-1]
            if mutation=='repeat':turns[3].text=turns[1].text
            if mutation=='figure':turns[1].text+=' The operator added 300 buses.'
            if mutation=='host':turns[1].host='A'
            if mutation=='language':
                for turn in turns:turn.text='नमस्ते यह समाचार है'
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):
                conv.validate_dialogue(turns,self.packet,'en',5)

    def test_native_script_validation_covers_all_four_languages(self):
        for language,(low,high) in conv.SCRIPT_RANGES.items():
            text=chr(low+21)*40
            self.assertTrue(conv.language_matches(text,language))
            self.assertFalse(conv.language_matches('This is English news.',language))

    @patch.object(conv,'_generate',side_effect=ValueError('Incomplete model JSON'))
    def test_invalid_model_has_one_bounded_repair_attempt(self,generate):
        with self.assertRaises(HTTPException) as failure:
            conv.create_script(self.stories,'en',5)
        self.assertEqual(failure.exception.status_code,502)
        self.assertEqual(generate.call_count,2)

    @patch.object(conv.requests,'post')
    def test_model_schema_requires_references_and_limits_valid_ids(self,post):
        post.return_value.json.return_value=dict(done=True,message=dict(content=json.dumps({'turns':[t.model_dump() for t in sample_turns()]})))
        conv._generate(self.packet,'en',100,'Cover the source.')
        schema=post.call_args.kwargs['json']['format']['$defs']['Turn']
        self.assertIn('sources',schema['required'])
        self.assertEqual(schema['properties']['sources']['items']['enum'],[0])

    def test_citation_markers_do_not_become_spoken_numerical_claims(self):
        turns=sample_turns()
        turns[0].text+=' Source [0] reports this. The report confirms the service [0].'
        conv.clean_source_markers(turns,self.packet)
        self.assertNotIn('[0]',turns[0].text)
        self.assertIn('Publisher',turns[0].text)
        conv.validate_dialogue(turns,self.packet,'en',5)

    @patch.object(conv.requests,'post')
    def test_repair_unsupported_figure_uses_model_and_preserves_host(self,post):
        turns=sample_turns();turns[1].text+=' There are 300 vehicles.'
        post.return_value.json.return_value=dict(done=True,message=dict(content=json.dumps({'text':sample_turns()[1].text})))
        conv.repair_figures(turns,self.packet,'en')
        conv.validate_dialogue(turns,self.packet,'en',5)
        self.assertEqual(post.call_count,1)
        self.assertEqual(turns[1].host,'B')

    @patch.object(conv,'_generate')
    def test_validated_script_checkpoint_avoids_duplicate_model_generation(self,generate):
        count=[0]
        def section(*args,**kwargs):
            label=('opening','discussion','closing')[count[0]%3];count[0]+=1
            result=sample_turns()
            for turn in result:turn.text+=' '+label+'.'
            return result
        generate.side_effect=section
        with tempfile.TemporaryDirectory() as directory:
            first=conv.create_script(self.stories,'en',5,checkpoint=directory,speaking_rate=115)
            second=conv.create_script(self.stories,'en',5,checkpoint=directory,speaking_rate=115)
            self.assertEqual(first,second)
            self.assertEqual(generate.call_count,3)
            conv.create_script(self.stories,'en',5,checkpoint=directory,speaking_rate=120)
            self.assertEqual(generate.call_count,6)

    @patch.object(conv,'_generate')
    def test_long_duration_sections_preserve_all_selected_source_ids(self,generate):
        stories=[dict(title=label+' bus report',enriched_context=[label+' operators add a morning service.']) for label in ('Alpha','Beta','Gamma')]
        def response(packet,language,words,instruction,last_host=None,repair='',required_ids=None):
            if 'only a brief introduction' in instruction or 'only a concise closing' in instruction:
                label='opening' if instruction.startswith('Write only a brief introduction') else 'closing'
                return [conv.Turn(host=host,text=text+' '+label+'.',sources=[p['id'] for p in packet]) for host,text in zip('AB',[
                    'Welcome to the supplied transport reports. What services are described?',
                    'The reports describe the confirmed morning bus services for passengers.'])]
            turns=[]
            for item in packet:
                for host,text in zip('ABAB',[
                    'What does the '+item['headline']+' describe for passengers?',
                    item['context']+' The report provides that confirmed service detail.',
                    'Is further information available in the '+item['headline']+'?',
                    'The '+item['headline']+' does not specify additional operating details.']):
                    turns.append(conv.Turn(host=host,text=text,sources=[item['id']]))
            return turns
        generate.side_effect=response
        for minutes in (10,15,20,30):
            with self.subTest(minutes=minutes):
                turns=conv.create_script(stories,'en',minutes,speaking_rate=125)
                self.assertEqual({i for turn in turns for i in turn.sources},{0,1,2})
                self.assertEqual([turn.sources[0] for turn in turns if len(turn.sources)==1],[0]*4+[1]*4+[2]*4)

    def test_spelled_source_counts_and_decimal_format_are_valid_figures(self):
        self.assertIn('12',conv.source_numbers('Twelve schools participated.'))
        self.assertIn('250000',conv.source_numbers('Two lakh fifty thousand people.'))
        self.assertEqual(conv.numbers('85.50 and 05'),conv.numbers('85.5 and 5'))
        packet=conv.evidence_packet([dict(title='School festival',enriched_context=['Twelve schools participated.'])])
        turns=sample_turns();turns[1].text='The report says 12 schools participated in the festival.'
        conv.validate_dialogue(turns,packet,'en',5)

    def test_invented_verbatim_quote_is_rejected(self):
        turns=sample_turns();turns[1].text+=' The operator said "This will transform every journey forever".'
        with self.assertRaisesRegex(ValueError,'quotation'):
            conv.validate_dialogue(turns,self.packet,'en',5)

    def test_questions_are_not_misclassified_as_unquoted_speech(self):
        turns=sample_turns();turns[0].text='Welcome. Which morning service is described? When does the additional service begin?'
        conv.validate_dialogue(turns,self.packet,'en',5)

    def test_opening_is_a_greeting_rather_than_an_unintroduced_story(self):
        self.assertTrue(conv.opening_is_valid(sample_turns(),'en'))
        self.assertFalse(conv.opening_is_valid([conv.Turn(host='A',text='A satellite was launched.',sources=[0])],'en'))
        for language,markers in conv.INTRO_MARKERS.items():
            self.assertTrue(conv.opening_is_valid([conv.Turn(host='A',text=markers[0],sources=[])],language))

    def test_native_digit_comparison_preserves_figures(self):
        self.assertEqual(conv.numbers('₹६,५०० and २०२६'),conv.numbers('₹6,500 and 2026'))

    @patch.object(conv.requests,'post',side_effect=conv.requests.Timeout())
    def test_model_timeout_is_bounded_and_not_automatically_repeated(self,post):
        with self.assertRaises(HTTPException) as failure:
            conv.create_script(self.stories,'en',5)
        self.assertEqual(failure.exception.status_code,504)
        self.assertEqual(post.call_count,1)
        self.assertLessEqual(post.call_args.kwargs['timeout'][1],180)

    def test_split_text_does_not_lose_or_duplicate_words(self):
        text='A report with names, figures and punctuation. '*30
        self.assertEqual(' '.join(audio.split_text(text)), ' '.join(text.split()))


class SpeechTests(unittest.TestCase):
    @patch.object(audio,'speech_capabilities')
    def test_no_silent_language_or_accent_fallback(self,capability):
        capability.return_value=dict(ffmpeg_available=True,neural_available=False,desktop_available=True,desktop_voices=['David','Zira'])
        self.assertEqual(audio.select_provider('en','com'),('windows_desktop',['David','Zira']))
        for language,accent in [('en','co.in'),('en','co.uk'),('ml','com'),('ta','com'),('hi','com'),('kn','com')]:
            with self.subTest(language=language,accent=accent),self.assertRaises(HTTPException):
                audio.select_provider(language,accent)

    @patch.object(audio,'speech_capabilities')
    def test_neural_provider_language_voices_are_stable(self,capability):
        capability.return_value=dict(ffmpeg_available=True,neural_available=True)
        for code,pair in LANGUAGE_VOICES.items():
            self.assertEqual(audio.select_provider(code,'co.in'),('indic_parler',list(pair)))

    @patch.object(audio,'speech_capabilities')
    def test_installing_neural_model_preserves_working_us_voice_pair(self,capability):
        capability.return_value=dict(ffmpeg_available=True,neural_available=True,desktop_available=True,desktop_voices=['David','Zira'])
        self.assertEqual(audio.select_provider('en','com'),('windows_desktop',['David','Zira']))
        self.assertEqual(audio.select_provider('en','co.in'),('indic_parler',list(LANGUAGE_VOICES['en'])))

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg tools not installed')
    def test_real_audio_assembly_and_timeline_use_every_ordered_chunk(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory=Path(tmp)
            def synthesize(command,expected,progress):
                chunks=json.loads((directory/'speech-manifest.json').read_text())
                for item in chunks:
                    with wave.open(str(directory/'chunks'/(item['id']+'.wav')),'wb') as wav:
                        wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(24000)
                        signal=random.Random(42)
                        wav.writeframes(struct.pack('<4800h',*(signal.randint(-1000,1000) for _ in range(4800))))
            with patch.object(audio,'run_worker',side_effect=synthesize):
                result=audio.render_episode(sample_turns(),'en','com',directory,lambda *a:None,('test',['One','Two']))
            self.assertGreater(result['path'].stat().st_size,100)
            self.assertEqual([chunk['host'] for chunk in result['timeline']],list('ABAB'))
            self.assertEqual([chunk['text'] for chunk in result['timeline']],[t.text for t in sample_turns()])
            self.assertGreater(result['duration_seconds'],.8)
            self.assertTrue(all(a['end']<=b['start'] for a,b in zip(result['timeline'],result['timeline'][1:])))
            (directory/'broken.wav').write_bytes(b'not audio')
            with self.assertRaises(HTTPException):audio.probe_duration(directory/'broken.wav')


class LogPrivacyTests(unittest.TestCase):
    def test_opaque_job_capability_is_redacted_in_access_logs(self):
        import logging
        from backend.app.core.runtime import EpisodeAccessRedaction
        value='a'*32
        record=logging.LogRecord('uvicorn.access',logging.INFO,'test',1,'%s %s',('GET','/api/episode/jobs/'+value+'/result'),None)
        EpisodeAccessRedaction().filter(record)
        self.assertNotIn(value,record.getMessage())
        self.assertIn('[redacted]',record.getMessage())


class EpisodeJobTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory()
        self.snapshots_patch=patch.dict(jobs.snapshots,clear=True);self.snapshots_patch.start()
        self.config=replace(load_settings({}),artifact_directory=Path(self.temporary.name))
        self.settings_patch=patch.object(jobs,'settings',self.config);self.settings_patch.start()
        self.executor_patch=patch.object(jobs.executor,'submit',side_effect=lambda fn,*args:fn(*args));self.executor_patch.start()
        self.client=TestClient(app)
        self.payload=dict(minutes=5,main_articles=[dict(title='An Indian news report',summary='A source report.')])

    def tearDown(self):
        self.executor_patch.stop();self.settings_patch.stop();self.snapshots_patch.stop();self.temporary.cleanup()

    @patch.object(jobs,'build_episode',return_value=dict(mp3='ZmFrZQ==',turns=[dict(host='A',text='Test')]))
    def test_job_completion_and_result(self,build):
        response=self.client.post('/api/episode/jobs',json=self.payload)
        self.assertEqual(response.status_code,202)
        job=response.json()['job_id']
        self.assertEqual(self.client.get('/api/episode/jobs/'+job).json()['state'],'completed')
        self.assertEqual(self.client.get('/api/episode/jobs/'+job+'/result').json()['mp3'],'ZmFrZQ==')
        self.assertEqual(self.client.post('/api/episode/jobs/'+job+'/retry').status_code,409)

    @patch.object(jobs,'build_episode')
    def test_failure_preserves_completed_work_and_retry(self,build):
        def failing(request,directory,progress):
            (directory/'checkpoint.txt').write_text('retained')
            raise HTTPException(503,'Speech failed')
        build.side_effect=failing
        job=self.client.post('/api/episode/jobs',json=self.payload).json()['job_id']
        self.assertEqual(self.client.get('/api/episode/jobs/'+job).json()['state'],'failed')
        self.assertEqual(self.client.get('/api/episode/jobs/'+job+'/result').status_code,409)
        def recover(request,directory,progress):
            self.assertEqual((directory/'checkpoint.txt').read_text(),'retained')
            return dict(mp3='recovered',turns=[])
        build.side_effect=recover
        self.assertEqual(self.client.post('/api/episode/jobs/'+job+'/retry').status_code,202)
        self.assertEqual(self.client.get('/api/episode/jobs/'+job).json()['state'],'completed')

    def test_invalid_id_missing_job_and_expiry(self):
        self.assertEqual(self.client.get('/api/episode/jobs/not-a-capability').status_code,404)
        path=jobs.root()/('a'*32);path.mkdir();(path/'private.txt').write_text('temporary')
        os.utime(path,(time.time()-90000,time.time()-90000))
        jobs.cleanup();self.assertFalse(path.exists())

    def test_concurrency_limit_is_not_a_daily_quota(self):
        self.assertTrue(jobs.capacity.acquire(blocking=False))
        try:
            self.assertEqual(self.client.post('/api/episode/jobs',json=self.payload).status_code,429)
        finally:jobs.capacity.release()

    def test_transient_windows_replace_lock_retries_atomic_write(self):
        path=Path(self.temporary.name)/'test.json'
        original=Path.replace
        attempts=[]
        def replace_once(file,target):
            attempts.append(1)
            if len(attempts)==1:raise PermissionError('Fixture sharing violation')
            return original(file,target)
        with patch.object(Path,'replace',new=replace_once),patch.object(jobs.time,'sleep'):
            jobs.write_json(path,{'state':'completed'})
        self.assertEqual(json.loads(path.read_text())['state'],'completed')
        self.assertEqual(len(attempts),2)
        self.assertFalse(list(path.parent.glob('*.tmp')))

    @patch.object(jobs,'build_episode',side_effect=HTTPException(504,'Local model timed out; saved work remains.'))
    def test_actual_error_survives_status_file_write_failure(self,build):
        path=jobs.root()/('c'*32);path.mkdir()
        jobs.write_json(path/'status.json',dict(state='running',stage='validating_script'))
        self.assertTrue(jobs.capacity.acquire(blocking=False))
        jobs.begin('c'*32)
        with patch.object(jobs,'write_json',side_effect=PermissionError('Fixture locked file')):
            jobs.work('c'*32, EpisodeRequest(**self.payload))
        state=jobs.status('c'*32)
        self.assertEqual(state['state'],'failed')
        self.assertEqual(state['error_status'],504)
        self.assertIn('timed out',state['message'])
        self.assertNotIn('restart',state['message'])
        self.assertNotIn('_instance',state)

    @patch.object(jobs,'build_episode',side_effect=HTTPException(504,'The local model timed out.'))
    def test_terminal_journal_recovers_true_failure_when_status_file_is_locked(self,build):
        job='1'*32;path=jobs.root()/job;path.mkdir()
        self.assertTrue(jobs.capacity.acquire(blocking=False));jobs.begin(job)
        original=jobs.write_json
        def locked_status(target,value):
            if Path(target).name=='status.json':raise PermissionError('Fixture target locked')
            return original(target,value)
        with patch.object(jobs,'write_json',side_effect=locked_status):
            jobs.work(job,EpisodeRequest(**self.payload))
        self.assertTrue((path/'terminal-state.json').exists())
        jobs.snapshots.pop(job,None)
        state=jobs.status(job)
        self.assertEqual(state['state'],'failed')
        self.assertEqual(state['error_status'],504)
        self.assertIn('timed out',state['message'])
        self.assertNotIn('restart',state['message'])

    def test_polling_and_completion_are_coordinated(self):
        job='d'*32;path=jobs.root()/job;path.mkdir()
        jobs.begin(job)
        ready=threading.Event();release=threading.Event()
        def complete():
            ready.set();release.wait(1)
            jobs.publish(job,state='completed',stage='completed',message='Ready')
            with jobs.lock:jobs.active.discard(job);jobs.timings.pop(job,None)
        thread=threading.Thread(target=complete);thread.start();ready.wait(1)
        try:
            self.assertEqual(jobs.status(job)['state'],'running')
            release.set();thread.join(2)
            self.assertEqual(jobs.status(job)['state'],'completed')
        finally:
            release.set();thread.join(2);jobs.active.discard(job);jobs.timings.pop(job,None)

    def test_live_worker_emits_heartbeat_and_elapsed_time(self):
        job='e'*32;path=jobs.root()/job;path.mkdir();started=threading.Event();finish=threading.Event()
        def build(request,directory,progress):
            progress('creating_conversation','Writing discussion',0,7);started.set();finish.wait(2)
            return {'mp3':'fixture','turns':[]}
        from backend.app.services.episode_service import EpisodeRequest
        self.assertTrue(jobs.capacity.acquire(blocking=False));jobs.begin(job)
        with patch.object(jobs,'build_episode',side_effect=build),patch.object(jobs,'HEARTBEAT_SECONDS',.01):
            worker=threading.Thread(target=jobs.work,args=(job,EpisodeRequest(**self.payload)));worker.start();started.wait(1)
            try:
                first=jobs.status(job);time.sleep(.04);second=jobs.status(job)
                self.assertEqual(second['state'],'running')
                self.assertNotEqual(first['heartbeat_at'],second['heartbeat_at'])
                self.assertGreaterEqual(second['elapsed_seconds'],first['elapsed_seconds'])
                self.assertEqual(second['stage'],'creating_conversation')
            finally:
                finish.set();worker.join(3)
        self.assertEqual(jobs.status(job)['state'],'completed')

    def test_missing_worker_is_not_claimed_to_be_a_server_restart(self):
        job='f'*32;path=jobs.root()/job;path.mkdir()
        jobs.write_json(path/'status.json',{'state':'running','stage':'validating_script','_instance':jobs.INSTANCE})
        state=jobs.status(job)
        self.assertEqual(state['state'],'failed')
        self.assertNotIn('restart',state['message'])

    def test_interrupted_job_is_resumable(self):
        path=jobs.root()/('b'*32);path.mkdir()
        jobs.write_json(path/'status.json',dict(state='running',stage='creating_conversation'))
        self.assertEqual(jobs.status('b'*32)['state'],'interrupted')
