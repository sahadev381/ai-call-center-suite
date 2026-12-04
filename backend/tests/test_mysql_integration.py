"""Opt-in MySQL tests. Creates and drops only uniquely named test databases."""
import asyncio
import os
import sys
import unittest
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aiomysql
from database import Database


@unittest.skipUnless(os.getenv('MYSQL_INTEGRATION') == '1', 'set MYSQL_INTEGRATION=1 for isolated MySQL integration tests')
class MySQLIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.admin = await aiomysql.connect(
            host=os.getenv('MYSQL_TEST_HOST', '127.0.0.1'),
            port=int(os.getenv('MYSQL_TEST_PORT', '3306')),
            user=os.getenv('MYSQL_TEST_USER', 'root'),
            password=os.environ['MYSQL_TEST_PASSWORD'],
            autocommit=True,
        )
        self.addAsyncCleanup(self.close_admin)
        # Names are generated internally and cannot refer to an existing app DB.
        suffix = uuid4().hex
        self.radius_name = f'ci_radius_{suffix}'
        self.app_name = f'ci_app_{suffix}'
        self.created_databases = []
        self.addAsyncCleanup(self.drop_test_databases)
        async with self.admin.cursor() as cursor:
            await cursor.execute(f'CREATE DATABASE `{self.radius_name}`')
            self.created_databases.append(self.radius_name)
            await cursor.execute(f'CREATE DATABASE `{self.app_name}`')
            self.created_databases.append(self.app_name)
            await cursor.execute(f'USE `{self.radius_name}`')
            await cursor.execute('CREATE TABLE userinfo (username VARCHAR(64), name VARCHAR(100), phone VARCHAR(20), email VARCHAR(100), address TEXT)')
            await cursor.execute('CREATE TABLE radusergroup (username VARCHAR(64), groupname VARCHAR(64))')
            await cursor.execute('CREATE TABLE radcheck (username VARCHAR(64), attribute VARCHAR(64), value VARCHAR(255))')
            await cursor.execute('INSERT INTO userinfo (username, name, phone) VALUES (%s, %s, %s)', ('test-user', 'Test', '55501'))
        self.db = Database()
        common = {'host': os.getenv('MYSQL_TEST_HOST', '127.0.0.1'),
                  'port': int(os.getenv('MYSQL_TEST_PORT', '3306')),
                  'user': os.getenv('MYSQL_TEST_USER', 'root'),
                  'password': os.environ['MYSQL_TEST_PASSWORD']}
        self.db.radius_config = {**common, 'db': self.radius_name}
        self.db.app_config = {**common, 'db': self.app_name}
        self.addAsyncCleanup(self.db.disconnect)
        await self.db.connect()

    async def close_admin(self):
        self.admin.close()

    async def drop_test_databases(self):
        async with self.admin.cursor() as cursor:
            for name in reversed(self.created_databases):
                await cursor.execute(f'DROP DATABASE IF EXISTS `{name}`')

    async def test_legacy_migration_and_customer_actions(self):
        async with self.db.app_pool.acquire() as conn:
            async with conn.cursor() as cursor:
                # Recreate legacy column types in otherwise empty test tables.
                for table in ('tickets', 'appointments', 'call_logs'):
                    await cursor.execute(f'ALTER TABLE `{table}` MODIFY COLUMN user_id INT NULL')
                migration = (Path(__file__).resolve().parents[1] / 'sql/migrations/001_radius_usernames.sql').read_text()
                statements = '\n'.join(line for line in migration.splitlines() if not line.strip().startswith('--')).split(';')
                for statement in statements:
                    if statement.strip():
                        await cursor.execute(statement)
                for table in ('tickets', 'appointments', 'call_logs'):
                    await cursor.execute(f"SHOW COLUMNS FROM `{table}` LIKE 'user_id'")
                    column = await cursor.fetchone()
                    self.assertEqual(column[1].lower(), 'varchar(64)')

        # Run concurrent creates to check distinct identifiers and real SQL writes.
        ticket_numbers = await asyncio.gather(*[
            self.db.create_ticket('55501', 'Connection issue') for _ in range(4)
        ])
        self.assertEqual(len(set(ticket_numbers)), 4)
        self.assertNotIn('ERROR', ticket_numbers)
        appointment_id = await self.db.create_appointment('55501', '2026-12-05', 'morning', 'Repair')
        self.assertGreater(appointment_id, 0)
        async with self.db.app_pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute('SELECT user_id FROM tickets')
                self.assertEqual([row[0] for row in await cursor.fetchall()], [None] * 4)
                await cursor.execute('SELECT user_id FROM appointments WHERE id = %s', (appointment_id,))
                self.assertIsNone((await cursor.fetchone())[0])
                # Verify the migrated schema supports usernames without creating
                # an association through the unverified-caller application path.
                await cursor.execute('INSERT INTO tickets (ticket_number, caller_id, user_id, issue) VALUES (%s, %s, %s, %s)',
                                     ('test-migration', '55501', 'test-user', 'Schema check'))
                await cursor.execute('SELECT user_id FROM tickets WHERE ticket_number = %s', ('test-migration',))
                self.assertEqual((await cursor.fetchone())[0], 'test-user')
        await self.db.check_connections()
