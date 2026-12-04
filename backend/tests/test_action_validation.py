"""AI arguments must be validated before external side effects."""
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from action_validation import validate_action
import main


class ActionValidationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        main.active_calls['c'] = {'caller_id': '555'}

    def tearDown(self):
        main.active_calls.clear()
        main.ai_engine.clear_conversation('c')

    def test_valid_actions_and_optional_defaults(self):
        ticket = validate_action('create_ticket', {'issue': '  Slow  ', 'description': 'Details'}, '555')
        self.assertEqual(ticket, {'issue': 'Slow', 'description': 'Details', 'priority': 'medium'})
        self.assertEqual(validate_action('create_lead', {'name': 'A', 'address': 'B'}, '555')['plan'], '')
        self.assertEqual(validate_action('schedule_appointment', {'date': '2026-12-31', 'time_slot': 'morning', 'purpose': 'Repair'}, '555')['date'], '2026-12-31')
        self.assertEqual(validate_action('check_billing', {}, '555')['query_type'], None)

    async def test_invalid_actions_do_not_touch_database(self):
        cases = [
            ('create_ticket', {'issue': '   ', 'description': 'x'}, '555'),
            ('create_ticket', {'issue': 'x', 'description': 'x', 'priority': 'urgent'}, '555'),
            ('create_ticket', {'issue': 'x' * 256, 'description': 'x'}, '555'),
            ('create_lead', {'name': 'Sam'}, '555'),
            ('create_lead', {'name': 'Sam', 'address': 'B', 'other': 'x'}, '555'),
            ('create_lead', {'name': 'Sam', 'address': 'B'}, 'Unknown'),
            ('schedule_appointment', {'date': '2026-02-30', 'time_slot': 'morning', 'purpose': 'x'}, '555'),
            ('schedule_appointment', {'date': '20261205', 'time_slot': 'morning', 'purpose': 'x'}, '555'),
            ('schedule_appointment', {'date': '2026-12-05', 'time_slot': 'noon', 'purpose': 'x'}, '555'),
            ('check_billing', {'query_type': 'invalid'}, '555'),
            ('not_supported', {}, '555'),
        ]
        with patch.object(main.db, 'create_ticket', new_callable=AsyncMock) as ticket, \
             patch.object(main.db, 'create_lead', new_callable=AsyncMock) as lead, \
             patch.object(main.db, 'create_appointment', new_callable=AsyncMock) as appointment, \
             patch.object(main.db, 'get_billing_info', new_callable=AsyncMock) as billing, \
             patch.object(main, 'play_tts', new_callable=AsyncMock) as tts:
            for name, arguments, caller in cases:
                with self.subTest(name=name, arguments=arguments, caller=caller):
                    await main.handle_function_call('c', {'name': name, 'arguments': arguments}, {'caller_id': caller})
                    self.assertIn('error', tts.await_args.args[1])
            for operation in (ticket, lead, appointment, billing):
                operation.assert_not_awaited()

    async def test_valid_lead_uses_normalized_data(self):
        with patch.object(main.db, 'create_lead', new=AsyncMock(return_value=1)) as create, \
             patch.object(main, 'play_tts', new_callable=AsyncMock):
            await main.handle_function_call('c', {'name': 'create_lead', 'arguments': {'name': ' Sam ', 'address': ' Main Road '}}, {'caller_id': '555'})
        create.assert_awaited_once_with(name='Sam', phone='555', address='Main Road', interested_plan='')
