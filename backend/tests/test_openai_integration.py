"""Offline tests for the pinned OpenAI SDK integration."""
import io
import sys
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ai_engine import AIEngine
from audio_processor import AudioProcessor
from openai.types.chat import ChatCompletion


def fake_client():
    client = MagicMock()
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=client)
    context.__aexit__ = AsyncMock(return_value=False)
    return client, context


def completion(message):
    return ChatCompletion.model_validate({
        'id': 'test', 'created': 0, 'model': 'test', 'object': 'chat.completion',
        'choices': [{'index': 0, 'finish_reason': 'stop', 'message': message}],
    })


class OpenAIIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_chat_and_function_call_responses(self):
        client, context = fake_client()
        client.chat.completions.create = AsyncMock(side_effect=[
            completion({'role': 'assistant', 'content': 'Hello'}),
            completion({'role': 'assistant', 'content': None, 'function_call': {'name': 'create_lead', 'arguments': '{"name":"Sam"}'}}),
        ])
        engine = AIEngine()
        with patch('ai_engine.AsyncOpenAI', return_value=context):
            reply = await engine.process_conversation('c', 'Hi', {})
            function = await engine.process_conversation('c', 'I am interested', {})
        self.assertEqual(reply['message'], 'Hello')
        self.assertEqual(function['function_call'], {'name': 'create_lead', 'arguments': {'name': 'Sam'}})
        self.assertEqual(client.chat.completions.create.await_count, 2)
        self.assertEqual(context.__aexit__.await_count, 2)

    async def test_tts_uses_async_speech_api(self):
        client, context = fake_client()
        client.audio.speech.create = AsyncMock(return_value=SimpleNamespace(content=b'wav'))
        with patch('ai_engine.AsyncOpenAI', return_value=context):
            output = await AIEngine().text_to_speech('Hello')
        self.assertEqual(output, b'wav')
        self.assertEqual(client.audio.speech.create.await_args.kwargs['response_format'], 'wav')
        context.__aexit__.assert_awaited_once()

    async def test_transcription_sends_valid_wav_in_memory(self):
        client, context = fake_client()
        client.audio.transcriptions.create = AsyncMock(return_value=SimpleNamespace(text=' hello '))
        with patch('audio_processor.AsyncOpenAI', return_value=context):
            result = await AudioProcessor().speech_to_text(b'\x00\x00' * 20)
        self.assertEqual(result, 'hello')
        file = client.audio.transcriptions.create.await_args.kwargs['file']
        self.assertEqual(file.name, 'audio.wav')
        with wave.open(io.BytesIO(file.getvalue()), 'rb') as wav:
            self.assertEqual((wav.getframerate(), wav.getnchannels(), wav.getsampwidth()), (16000, 1, 2))
            self.assertEqual(wav.readframes(20), b'\x00\x00' * 20)
        context.__aexit__.assert_awaited_once()

    async def test_sdk_errors_return_safe_fallback(self):
        client, context = fake_client()
        client.audio.transcriptions.create = AsyncMock(side_effect=RuntimeError('offline'))
        with patch('audio_processor.AsyncOpenAI', return_value=context):
            self.assertEqual(await AudioProcessor().speech_to_text(b'\x00\x00'), '')

    async def test_function_result_is_in_next_request_history(self):
        import copy
        client, context = fake_client()
        snapshots = []
        responses = iter([
            completion({'role': 'assistant', 'content': None, 'function_call': {'name': 'create_lead', 'arguments': '{"name":"Sam"}'}}),
            completion({'role': 'assistant', 'content': 'Your lead was registered.'}),
        ])
        async def create(**kwargs):
            snapshots.append(copy.deepcopy(kwargs['messages']))
            return next(responses)
        client.chat.completions.create = AsyncMock(side_effect=create)
        engine = AIEngine()
        with patch('ai_engine.AsyncOpenAI', return_value=context):
            await engine.process_conversation('c', 'Register me', {})
            engine.record_function_result('c', 'create_lead', 'Lead created')
            await engine.process_conversation('c', 'What happened?', {})
        self.assertEqual(snapshots[1][-3:], [
            {'role': 'assistant', 'content': None, 'function_call': {'name': 'create_lead', 'arguments': '{"name":"Sam"}'}},
            {'role': 'function', 'name': 'create_lead', 'content': 'Lead created'},
            {'role': 'user', 'content': 'What happened?'},
        ])
        engine.clear_conversation('c')
        engine.record_function_result('c', 'create_lead', 'late')
        self.assertNotIn('c', engine.conversations)

    def test_trimming_never_starts_with_orphaned_function_result(self):
        engine = AIEngine()
        engine.conversations['c'] = [{'role': 'system', 'content': 'system'}] + [
            {'role': 'user', 'content': 'filler'},
            {'role': 'assistant', 'function_call': {'name': 'f', 'arguments': '{}'}},
            {'role': 'function', 'name': 'f', 'content': 'ok'},
        ] + [{'role': 'user', 'content': 'x'} for _ in range(19)]
        engine._trim_conversation('c')
        self.assertLessEqual(len(engine.conversations['c']), 21)
        self.assertNotEqual(engine.conversations['c'][1]['role'], 'function')

    async def test_system_prompt_does_not_request_billing_disclosure(self):
        client, context = fake_client()
        client.chat.completions.create = AsyncMock(return_value=completion({'role': 'assistant', 'content': 'Contact accounts.'}))
        engine = AIEngine()
        with patch('ai_engine.AsyncOpenAI', return_value=context):
            await engine.process_conversation('existing', 'Billing?', {'user_type': 'existing', 'user_info': {'name': 'Test', 'plan': 'Standard', 'status': 'active'}})
            await engine.process_conversation('new', 'Billing?', {'user_type': 'new_lead'})
        for channel in ('existing', 'new'):
            prompt = engine.conversations[channel][0]['content'].lower()
            self.assertIn('identity verification', prompt)
            self.assertIn('never invent or disclose billing details', prompt)

    async def test_account_data_is_never_injected_into_system_prompt(self):
        client, context = fake_client()
        client.chat.completions.create = AsyncMock(return_value=completion({'role': 'assistant', 'content': 'How can I help?'}))
        engine = AIEngine()
        with patch('ai_engine.AsyncOpenAI', return_value=context):
            await engine.process_conversation('existing', 'Hello', {'user_type': 'existing', 'user_info': {'name': 'Secret Name', 'plan': 'Secret Plan', 'status': 'Secret Status'}})
            await engine.process_conversation('new', 'Hello', {'user_type': 'new_lead'})
        existing = engine.conversations['existing'][0]['content']
        self.assertEqual(existing, engine.conversations['new'][0]['content'])
        for secret in ('Secret Name', 'Secret Plan', 'Secret Status'):
            self.assertNotIn(secret, existing)
