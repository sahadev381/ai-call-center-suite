"""Unit tests; external ARI and database services are not contacted."""
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main
from fastapi import HTTPException


class CallTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        main.active_calls.clear()
        self.addCleanup(main.active_calls.clear)

    async def test_status_and_active_calls(self):
        main.active_calls['123'] = {'channel_id': '123', 'caller_id': '555',
                                    'start_time': '2026-01-01T00:00:00', 'status': 'active',
                                    'context': {'user_info': {'secret': 'private'}}}
        self.assertEqual((await main.root())['active_calls'], 1)
        self.assertEqual((await main.get_active_calls())['active_calls'], [{
            'channel_id': '123', 'caller_id': '555',
            'start_time': '2026-01-01T00:00:00', 'status': 'active',
        }])

    async def test_call_lifecycle(self):
        event = {'type': 'StasisStart', 'channel': {'id': '123', 'caller': {'number': '555'}}}
        with patch.object(main, 'answer_call', new_callable=AsyncMock) as answer, \
             patch.object(main, 'start_ai_conversation', new_callable=AsyncMock) as conversation:
            await main.handle_ari_event(event)
            await main.call_startup_tasks['123']
            answer.assert_awaited_once_with('123')
            conversation.assert_awaited_once_with('123', '555')
        self.assertEqual(main.active_calls['123']['caller_id'], '555')
        await main.handle_ari_event({'type': 'StasisEnd', 'channel': {'id': '123'}})
        self.assertNotIn('123', main.active_calls)

    async def test_hangup_preserves_ari_error_status(self):
        response = MagicMock(status=404)
        response_context = MagicMock()
        response_context.__aenter__ = AsyncMock(return_value=response)
        response_context.__aexit__ = AsyncMock(return_value=False)
        session = MagicMock()
        session.delete.return_value = response_context
        session_context = MagicMock()
        session_context.__aenter__ = AsyncMock(return_value=session)
        session_context.__aexit__ = AsyncMock(return_value=False)
        with patch.object(main.aiohttp, 'ClientSession', return_value=session_context):
            with self.assertRaises(HTTPException) as error:
                await main.hangup_call('missing')
        self.assertEqual(error.exception.status_code, 404)


class CorsConfigurationTests(unittest.TestCase):
    def test_origin_list_is_trimmed_and_wildcard_rejected(self):
        self.assertEqual(main.parse_cors_origins(' https://dashboard.example, ,https://admin.example '),
                         ['https://dashboard.example', 'https://admin.example'])
        self.assertEqual(main.parse_cors_origins(''), [])
        with self.assertRaises(ValueError):
            main.parse_cors_origins('https://dashboard.example,*')

    def test_preflight_uses_configured_allowlist(self):
        import os
        import subprocess
        script = '''
import asyncio
import main
async def run():
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "OPTIONS", "scheme": "https", "path": "/calls/active", "raw_path": b"/calls/active", "query_string": b"", "headers": [(b"origin", b"https://dashboard.example"), (b"access-control-request-method", b"GET")], "server": ("test", 443), "client": ("test", 1234)}
    messages = []
    async def receive(): return {"type": "http.request", "body": b"", "more_body": False}
    async def send(message): messages.append(message)
    await main.app(scope, receive, send)
    print(messages[0]["status"])
asyncio.run(run())
'''
        for origins, expected in [('', '400'), ('https://dashboard.example', '200'),
                                  ('https://other.example', '400')]:
            env = os.environ.copy()
            env['CORS_ORIGINS'] = origins
            result = subprocess.run([sys.executable, '-c', script],
                                    cwd=Path(__file__).resolve().parents[1], env=env,
                                    capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.strip(), expected)


class LifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_shutdown_cancels_ari_task_before_closing_database(self):
        stopped = []
        started = main.asyncio.Event()

        async def ari_worker():
            try:
                started.set()
                await main.asyncio.Event().wait()
            finally:
                stopped.append('ari')

        async def disconnect():
            stopped.append('database')

        with patch.object(main.db, 'connect', new_callable=AsyncMock), \
             patch.object(main.db, 'disconnect', new=AsyncMock(side_effect=disconnect)), \
             patch.object(main, 'ari_event_handler', side_effect=ari_worker):
            async with main.lifespan(main.app):
                await started.wait()
            self.assertEqual(stopped, ['ari', 'database'])

    async def test_shutdown_closes_database_even_if_ari_start_fails(self):
        with patch.object(main.db, 'connect', new_callable=AsyncMock), \
             patch.object(main.db, 'disconnect', new_callable=AsyncMock) as disconnect, \
             patch.object(main, 'start_ari_websocket', new=AsyncMock(side_effect=RuntimeError('failed'))):
            with self.assertRaises(RuntimeError):
                async with main.lifespan(main.app):
                    pass
            disconnect.assert_awaited_once()

    async def test_partial_database_startup_closes_created_pools(self):
        from database import Database
        pool = MagicMock()
        pool.wait_closed = AsyncMock()
        database = Database()
        with patch('database.aiomysql.create_pool', new=AsyncMock(side_effect=[pool, RuntimeError('database unavailable')])):
            with self.assertRaises(RuntimeError):
                await database.connect()
        pool.close.assert_called_once()
        pool.wait_closed.assert_awaited_once()
        self.assertIsNone(database.radius_pool)
        self.assertIsNone(database.app_pool)

    async def test_schema_failure_closes_both_pools(self):
        from database import Database
        pools = [MagicMock(), MagicMock()]
        for pool in pools:
            pool.wait_closed = AsyncMock()
        database = Database()
        with patch('database.aiomysql.create_pool', new=AsyncMock(side_effect=pools)), \
             patch.object(database, 'init_tables', new=AsyncMock(side_effect=RuntimeError('schema failed'))):
            with self.assertRaises(RuntimeError):
                await database.connect()
        for pool in pools:
            pool.close.assert_called_once()
            pool.wait_closed.assert_awaited_once()

    async def test_ari_normal_disconnect_waits_before_reconnecting(self):
        websocket = MagicMock()
        websocket.__aiter__.return_value = []
        ws_context = MagicMock()
        ws_context.__aenter__ = AsyncMock(return_value=websocket)
        ws_context.__aexit__ = AsyncMock(return_value=False)
        session = MagicMock()
        session.ws_connect.return_value = ws_context
        session_context = MagicMock()
        session_context.__aenter__ = AsyncMock(return_value=session)
        session_context.__aexit__ = AsyncMock(return_value=False)
        with patch.object(main.aiohttp, 'ClientSession', return_value=session_context), \
             patch.object(main.asyncio, 'sleep', new=AsyncMock(side_effect=main.asyncio.CancelledError)) as sleep:
            with self.assertRaises(main.asyncio.CancelledError):
                await main.ari_event_handler()
        sleep.assert_awaited_once_with(5)
        session.ws_connect.assert_called_once()


class HealthTests(unittest.IsolatedAsyncioTestCase):
    async def test_liveness_is_independent_of_dependencies(self):
        self.assertEqual(await main.liveness(), {'status': 'alive'})

    async def test_readiness_requires_both_dependencies(self):
        import json
        for connected, failure, status in [(True, None, 200), (False, None, 503),
                                           (True, RuntimeError('private details'), 503),
                                           (True, main.asyncio.TimeoutError(), 503)]:
            with self.subTest(connected=connected, failure=failure), \
                 patch.object(main, 'ari_connected', connected), \
                 patch.object(main.db, 'check_connections', new=AsyncMock(side_effect=failure)):
                response = await main.readiness()
                self.assertEqual(response.status_code, status)
                self.assertNotIn('private details', response.body.decode())
                payload = json.loads(response.body)
                self.assertEqual(payload['ari'], 'connected' if connected else 'disconnected')
                self.assertEqual(payload['database'], 'unavailable' if failure else 'ok')

    async def test_database_check_queries_both_pools(self):
        from database import Database
        database = Database()
        cursors = []
        for name in ('radius_pool', 'app_pool'):
            cursor = MagicMock()
            cursor.execute = AsyncMock()
            cursor_context = MagicMock()
            cursor_context.__aenter__ = AsyncMock(return_value=cursor)
            cursor_context.__aexit__ = AsyncMock(return_value=False)
            connection = MagicMock()
            connection.cursor.return_value = cursor_context
            acquire_context = MagicMock()
            acquire_context.__aenter__ = AsyncMock(return_value=connection)
            acquire_context.__aexit__ = AsyncMock(return_value=False)
            pool = MagicMock()
            pool.acquire.return_value = acquire_context
            setattr(database, name, pool)
            cursors.append(cursor)
        await database.check_connections()
        for cursor in cursors:
            cursor.execute.assert_awaited_once_with('SELECT 1')
        database.app_pool = None
        with self.assertRaises(RuntimeError):
            await database.check_connections()


class PrivacyTests(unittest.IsolatedAsyncioTestCase):
    def tearDown(self):
        main.active_calls.clear()

    async def test_call_and_dtmf_logs_omit_sensitive_values(self):
        with patch.object(main, 'answer_call', new_callable=AsyncMock), \
             patch.object(main, 'start_ai_conversation', new_callable=AsyncMock), \
             self.assertLogs(main.logger, level='INFO') as captured:
            await main.handle_ari_event({'type': 'StasisStart', 'channel': {'id': 'call', 'caller': {'number': 'private-number'}}})
            await main.call_startup_tasks['call']
            await main.handle_ari_event({'type': 'ChannelDtmfReceived', 'channel': {'id': 'call'}, 'digit': 'private-pin'})
        logs = '\n'.join(captured.output)
        self.assertNotIn('private-number', logs)
        self.assertNotIn('private-pin', logs)

    async def test_audio_and_function_logs_omit_customer_text(self):
        socket = MagicMock()
        socket.headers = {'authorization': 'Bearer ' + 't' * 32}
        socket.accept = AsyncMock()
        socket.close = AsyncMock()
        socket.receive_bytes = AsyncMock(side_effect=[b'x' * 16000, main.WebSocketDisconnect()])
        main.active_calls['call'] = {'context': {}}
        with patch.dict(main.os.environ, {'AUDIO_WS_TOKEN': 't' * 32}), \
             patch.object(main.audio_processor, 'speech_to_text', new=AsyncMock(return_value='private transcript')), \
             patch.object(main.ai_engine, 'process_conversation', new=AsyncMock(return_value={})), \
             patch.object(main, 'play_tts', new_callable=AsyncMock), \
             self.assertLogs(main.logger, level='INFO') as captured:
            await main.websocket_audio_endpoint(socket, 'call')
            await main.handle_function_call('call', {'name': 'other', 'arguments': {'address': 'private address'}}, {})
        logs = '\n'.join(captured.output)
        self.assertNotIn('private transcript', logs)
        self.assertNotIn('private address', logs)


class FunctionActionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        main.active_calls['action'] = {'channel_id': 'action'}
        main.ai_engine.conversations['action'] = [
            {'role': 'system', 'content': 'system'},
            {'role': 'assistant', 'content': None, 'function_call': {'name': 'create_lead', 'arguments': '{}'}},
        ]

    def tearDown(self):
        main.active_calls.clear()
        main.ai_engine.clear_conversation('action')

    async def test_database_failure_does_not_report_success(self):
        with patch.object(main.db, 'create_lead', new=AsyncMock(return_value=0)), \
             patch.object(main, 'play_tts', new_callable=AsyncMock) as play:
            await main.handle_function_call('action', {'name': 'create_lead', 'arguments': {'name': 'Sam', 'address': 'Example Road'}}, {'caller_id': '555'})
        message = play.await_args.args[1]
        self.assertIn('error', message)
        self.assertNotIn('registered your interest', message)
        self.assertEqual(main.ai_engine.conversations['action'][-1], {'role': 'function', 'name': 'create_lead', 'content': message})

    async def test_stasis_end_clears_conversation_even_if_call_missing(self):
        del main.active_calls['action']
        await main.handle_ari_event({'type': 'StasisEnd', 'channel': {'id': 'action'}})
        self.assertNotIn('action', main.ai_engine.conversations)

    async def test_late_action_does_not_recreate_history_or_play_audio(self):
        async def finish_after_hangup(**kwargs):
            main.active_calls.pop('action')
            main.ai_engine.clear_conversation('action')
            return 42
        with patch.object(main.db, 'create_lead', new=AsyncMock(side_effect=finish_after_hangup)), \
             patch.object(main, 'play_tts', new_callable=AsyncMock) as play:
            await main.handle_function_call('action', {'name': 'create_lead', 'arguments': {'name': 'Sam', 'address': 'Example Road'}}, {'caller_id': '555'})
        self.assertNotIn('action', main.ai_engine.conversations)
        play.assert_not_awaited()


class LookupFailureTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        main.active_calls['lookup'] = {'caller_id': '555'}

    def tearDown(self):
        main.active_calls.clear()
        main.ai_engine.clear_conversation('lookup')

    async def test_start_does_not_query_account_using_unverified_caller_id(self):
        with patch.object(main.db, 'get_user_by_phone', new_callable=AsyncMock) as lookup, \
             patch.object(main, 'play_tts', new_callable=AsyncMock) as tts, \
             patch.object(main, 'start_audio_bridge', new_callable=AsyncMock) as bridge:
            await main.start_ai_conversation('lookup', '555')
        lookup.assert_not_awaited()
        self.assertNotIn('context', main.active_calls['lookup'])
        self.assertIn('welcome', tts.await_args.args[1])
        bridge.assert_awaited_once_with('lookup')

    async def test_billing_is_not_queried_without_identity_verification(self):
        main.ai_engine.conversations['lookup'] = [
            {'role': 'system', 'content': 'system'},
            {'role': 'assistant', 'function_call': {'name': 'check_billing', 'arguments': '{}'}},
        ]
        with patch.object(main.db, 'get_billing_info', new_callable=AsyncMock) as lookup, \
             patch.object(main, 'play_tts', new_callable=AsyncMock) as tts:
            await main.handle_function_call('lookup', {'name': 'check_billing', 'arguments': {}}, {'caller_id': '555'})
        lookup.assert_not_awaited()
        message = tts.await_args.args[1]
        self.assertIn('verify your identity', message)
        self.assertNotIn('connect you', message)
        self.assertEqual(main.ai_engine.conversations['lookup'][-1]['content'], message)


class ConcurrentCallSetupTests(unittest.IsolatedAsyncioTestCase):
    async def asyncTearDown(self):
        tasks = list(main.all_startup_tasks)
        for task in tasks:
            task.cancel()
        await main.asyncio.gather(*tasks, return_exceptions=True)
        main.active_calls.clear()
        main.call_startup_tasks.clear()
        main.all_startup_tasks.clear()

    async def test_slow_first_call_does_not_block_other_events_and_end_cancels(self):
        started = main.asyncio.Event()
        cancelled = main.asyncio.Event()
        async def answer(channel):
            if channel == 'first':
                started.set()
                try:
                    await main.asyncio.Event().wait()
                finally:
                    cancelled.set()

        start1 = {'type': 'StasisStart', 'channel': {'id': 'first', 'caller': {'number': '1'}}}
        start2 = {'type': 'StasisStart', 'channel': {'id': 'second', 'caller': {'number': '2'}}}
        with patch.object(main, 'answer_call', new=AsyncMock(side_effect=answer)), \
             patch.object(main, 'start_ai_conversation', new_callable=AsyncMock) as conversation:
            await main.handle_ari_event(start1)
            first_task = main.call_startup_tasks['first']
            await started.wait()
            await main.handle_ari_event(start2)
            await main.call_startup_tasks['second']
            conversation.assert_awaited_once_with('second', '2')
            await main.handle_ari_event({'type': 'StasisEnd', 'channel': {'id': 'first'}})
            await main.asyncio.gather(first_task, return_exceptions=True)
            self.assertTrue(cancelled.is_set())
            self.assertNotIn('first', main.active_calls)
            conversation.assert_awaited_once()

    async def test_duplicate_start_does_not_launch_another_task(self):
        event = {'type': 'StasisStart', 'channel': {'id': 'same'}}
        async def block(_):
            await main.asyncio.Event().wait()
        with patch.object(main, 'answer_call', new=AsyncMock(side_effect=block)) as answer:
            await main.handle_ari_event(event)
            original = main.call_startup_tasks['same']
            await main.handle_ari_event(event)
            self.assertIs(main.call_startup_tasks['same'], original)
            await main.asyncio.sleep(0)
            answer.assert_awaited_once()

    async def test_shutdown_cancels_pending_setup_before_database_disconnect(self):
        order = []
        started = main.asyncio.Event()
        async def answer(_):
            started.set()
            try:
                await main.asyncio.Event().wait()
            finally:
                order.append('call')
        async def disconnect():
            order.append('database')
        async def ari_worker():
            await main.asyncio.Event().wait()
        with patch.object(main.db, 'connect', new_callable=AsyncMock), \
             patch.object(main.db, 'disconnect', new=AsyncMock(side_effect=disconnect)), \
             patch.object(main, 'answer_call', new=AsyncMock(side_effect=answer)), \
             patch.object(main, 'ari_event_handler', new=AsyncMock(side_effect=ari_worker)):
            async with main.lifespan(main.app):
                await main.handle_ari_event({'type': 'StasisStart', 'channel': {'id': 'shutdown'}})
                await started.wait()
        self.assertEqual(order, ['call', 'database'])
        self.assertEqual(main.active_calls, {})


class CallerPrivacyTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        main.active_calls['privacy'] = {'caller_id': '555'}

    def tearDown(self):
        main.active_calls.clear()
        main.ai_engine.clear_conversation('privacy')

    async def test_greeting_does_not_disclose_account_or_lookup_result(self):
        greetings = []
        for user in ({'name': 'Private Name', 'plan': 'Private Plan', 'status': 'Private Status', 'email': 'private@example.test'}, None):
            with self.subTest(user=user), \
                 patch.object(main.db, 'get_user_by_phone', new=AsyncMock(return_value=user)), \
                 patch.object(main, 'play_tts', new_callable=AsyncMock) as tts, \
                 patch.object(main, 'start_audio_bridge', new_callable=AsyncMock):
                await main.start_ai_conversation('privacy', '555')
                greetings.append(tts.await_args.args[1])
                self.assertNotIn('context', main.active_calls['privacy'])
        self.assertEqual(greetings[0], greetings[1])
        for secret in ('Private Name', 'Private Plan', 'Private Status', 'private@example.test'):
            self.assertNotIn(secret, greetings[0])

    async def test_audio_processing_does_not_pass_lookup_context_to_ai(self):
        socket = MagicMock()
        socket.headers = {'authorization': 'Bearer ' + 't' * 32}
        socket.accept = AsyncMock()
        socket.close = AsyncMock()
        socket.receive_bytes = AsyncMock(side_effect=[b'x' * 16000, main.WebSocketDisconnect()])
        main.active_calls['privacy']['context'] = {'user_type': 'existing', 'user_info': {'name': 'Private Name'}}
        with patch.dict(main.os.environ, {'AUDIO_WS_TOKEN': 't' * 32}), \
             patch.object(main.audio_processor, 'speech_to_text', new=AsyncMock(return_value='hello')), \
             patch.object(main.ai_engine, 'process_conversation', new=AsyncMock(return_value={})) as process:
            await main.websocket_audio_endpoint(socket, 'privacy')
        self.assertEqual(process.await_args.kwargs['context'], {})


class AudioAccessTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        main.active_calls['c'] = {'caller_id': '555'}
        self.socket = MagicMock()
        self.socket.accept = AsyncMock()
        self.socket.close = AsyncMock()
        self.socket.receive_bytes = AsyncMock()

    def tearDown(self):
        main.active_calls.clear()

    async def test_denies_missing_short_wrong_token_and_unknown_channel(self):
        token = 't' * 32
        cases = [('', 'Bearer ' + token, 'c'), ('short', 'Bearer short', 'c'),
                 (token, '', 'c'), (token, 'Bearer ' + 'x' * 32, 'c'),
                 (token, 'Bearer ' + token, 'unknown'), (token, 'Basic ' + token, 'c')]
        for configured, header, channel in cases:
            with self.subTest(configured=bool(configured), channel=channel):
                self.socket.reset_mock()
                self.socket.headers = {'authorization': header}
                with patch.dict(main.os.environ, {'AUDIO_WS_TOKEN': configured}):
                    await main.websocket_audio_endpoint(self.socket, channel)
                self.socket.close.assert_awaited_once_with(code=1008)
                self.socket.accept.assert_not_awaited()
                self.socket.receive_bytes.assert_not_awaited()

    async def test_oversized_frame_is_rejected_before_processing(self):
        self.socket.headers = {'authorization': 'Bearer ' + 't' * 32}
        self.socket.receive_bytes.side_effect = [b'', b'x' * (main.MAX_AUDIO_FRAME_BYTES + 1)]
        with patch.dict(main.os.environ, {'AUDIO_WS_TOKEN': 't' * 32}), \
             patch.object(main.audio_processor, 'speech_to_text', new_callable=AsyncMock) as stt:
            await main.websocket_audio_endpoint(self.socket, 'c')
        self.socket.accept.assert_awaited_once()
        self.socket.close.assert_awaited_once_with(code=1009)
        stt.assert_not_awaited()
