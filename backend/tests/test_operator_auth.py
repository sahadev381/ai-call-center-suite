"""ASGI-level checks for operator authentication, without starting services."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx
import main


class OperatorAuthTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url='http://test')
        self.addAsyncCleanup(self.client.aclose)
        main.active_calls['auth-test'] = {'channel_id': 'auth-test', 'caller_id': '555', 'status': 'active'}
        self.addCleanup(main.active_calls.clear)

    async def test_endpoints_fail_closed_and_health_stays_available(self):
        for setting in ('', 'short'):
            with patch.dict(os.environ, {'OPERATOR_API_TOKEN': setting}):
                self.assertEqual((await self.client.get('/')).status_code, 503)
                self.assertEqual((await self.client.get('/calls/active')).status_code, 503)
                self.assertEqual((await self.client.post('/calls/auth-test/hangup')).status_code, 503)
                self.assertEqual((await self.client.get('/health/live')).status_code, 200)

    async def test_missing_and_wrong_tokens_cannot_access_or_hang_up(self):
        with patch.dict(os.environ, {'OPERATOR_API_TOKEN': 's' * 32}), \
             patch.object(main.aiohttp, 'ClientSession') as session:
            for headers in ({}, {'Authorization': 'Bearer ' + 'x' * 32}, {'Authorization': 'Basic ' + 's' * 32}):
                for method, path in [('GET', '/'), ('GET', '/calls/active'), ('POST', '/calls/auth-test/hangup')]:
                    response = await self.client.request(method, path, headers=headers)
                    self.assertEqual(response.status_code, 401)
                    self.assertEqual(response.headers['www-authenticate'], 'Bearer')
                    self.assertNotIn('555', response.text)
            session.assert_not_called()

    async def test_correct_token_can_read_and_hang_up(self):
        response = MagicMock(status=204)
        response_context = MagicMock()
        response_context.__aenter__ = AsyncMock(return_value=response)
        response_context.__aexit__ = AsyncMock(return_value=False)
        session = MagicMock()
        session.delete.return_value = response_context
        session_context = MagicMock()
        session_context.__aenter__ = AsyncMock(return_value=session)
        session_context.__aexit__ = AsyncMock(return_value=False)
        headers = {'Authorization': 'Bearer ' + 's' * 32}
        with patch.dict(os.environ, {'OPERATOR_API_TOKEN': 's' * 32}), \
             patch.object(main.aiohttp, 'ClientSession', return_value=session_context):
            self.assertEqual((await self.client.get('/', headers=headers)).status_code, 200)
            calls = await self.client.get('/calls/active', headers=headers)
            self.assertEqual(calls.json()['active_calls'][0]['caller_id'], '555')
            self.assertEqual((await self.client.post('/calls/auth-test/hangup', headers=headers)).status_code, 200)
            session.delete.assert_called_once()
