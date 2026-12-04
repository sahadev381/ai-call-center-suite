"""Offline checks of database statements; no SQL server is started."""
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from database import Database


def database_with_cursor():
    db = Database()
    cursor = MagicMock()
    cursor.execute = AsyncMock()
    cursor.lastrowid = 17
    cursor_context = MagicMock()
    cursor_context.__aenter__ = AsyncMock(return_value=cursor)
    cursor_context.__aexit__ = AsyncMock(return_value=False)
    conn = MagicMock()
    conn.cursor.return_value = cursor_context
    acquire = MagicMock()
    acquire.__aenter__ = AsyncMock(return_value=conn)
    acquire.__aexit__ = AsyncMock(return_value=False)
    db.app_pool = MagicMock()
    db.app_pool.acquire.return_value = acquire
    return db, cursor


class SchemaTests(unittest.IsolatedAsyncioTestCase):
    async def test_initializer_uses_string_usernames(self):
        db, cursor = database_with_cursor()
        await db.init_tables()
        statements = [call.args[0] for call in cursor.execute.await_args_list]
        self.assertEqual(len(statements), 4)
        for index in (0, 2, 3):
            self.assertIn('user_id VARCHAR(64) NULL', statements[index])

    async def test_tickets_are_distinct_and_not_linked_by_caller_id(self):
        db, cursor = database_with_cursor()
        with patch.object(db, 'get_user_by_phone', new_callable=AsyncMock) as lookup:
            first = await db.create_ticket('555', 'Internet down')
            second = await db.create_ticket('555', 'Slow internet')
        lookup.assert_not_awaited()
        self.assertNotEqual(first, second)
        self.assertRegex(first, r'^TKT-[0-9a-f]{32}$')
        inserts = cursor.execute.await_args_list
        self.assertEqual(inserts[0].args[1][0], first)
        self.assertIsNone(inserts[0].args[1][2])
        self.assertEqual(inserts[1].args[1][0], second)
        self.assertLessEqual(len(first), 50)

    async def test_appointment_not_linked_by_caller_id(self):
        db, cursor = database_with_cursor()
        with patch.object(db, 'get_user_by_phone', new_callable=AsyncMock) as lookup:
            result = await db.create_appointment('555', '2026-12-05', 'morning')
        lookup.assert_not_awaited()
        self.assertEqual(result, 17)
        self.assertIsNone(cursor.execute.await_args.args[1][1])

    async def test_call_log_not_linked_by_caller_id(self):
        db, cursor = database_with_cursor()
        with patch.object(db, 'get_user_by_phone', new_callable=AsyncMock) as lookup:
            await db.log_call('channel', '555')
        lookup.assert_not_awaited()
        self.assertIsNone(cursor.execute.await_args.args[1][2])

    async def test_customer_lookup_distinguishes_no_match_from_database_error(self):
        db, cursor = database_with_cursor()
        db.radius_pool = db.app_pool
        cursor.fetchone = AsyncMock(return_value=None)
        self.assertIsNone(await db.get_user_by_phone('555'))
        cursor.execute.side_effect = RuntimeError('sensitive detail')
        with self.assertRaisesRegex(RuntimeError, 'Customer lookup unavailable'):
            await db.get_user_by_phone('555')

    async def test_billing_lookup_distinguishes_no_match_from_database_error(self):
        db, cursor = database_with_cursor()
        db.radius_pool = db.app_pool
        cursor.fetchone = AsyncMock(return_value=None)
        self.assertIsNone(await db.get_billing_info('555'))
        cursor.execute.side_effect = RuntimeError('sensitive detail')
        with self.assertRaisesRegex(RuntimeError, 'Billing lookup unavailable'):
            await db.get_billing_info('555')
