# Database migrations

## 001: Radius usernames in application tables

Older versions of the Python table initializer created `user_id` in `tickets`,
`appointments`, and `call_logs` as an integer, although it was intended to store Radius
usernames (strings). Freshly initialized tables and the supplied app
schema use `VARCHAR(64)`. `CREATE TABLE IF NOT EXISTS` does not modify existing
tables, so existing installations need a deliberate migration.

1. Stop application writes. Take a verified database backup and practice restore
   on an isolated copy. Inspect each table with `SHOW CREATE TABLE tickets`,
   `SHOW CREATE TABLE appointments`, and `SHOW CREATE TABLE call_logs`. Check
   custom triggers, indexes, foreign keys and dependencies before changing types.
2. Test `backend/sql/migrations/001_radius_usernames.sql` against that copy,
   specifying the **application database** explicitly. The file changes all
   three columns; skip or adapt statements only after reviewing local schema.
   MySQL DDL may implicitly commit and lock tables: it is not an atomic rollback.
3. After approval, run it during a maintenance window, e.g.
   `mysql -u <db-user> -p <application-database> < backend/sql/migrations/001_radius_usernames.sql`.
   Enter credentials interactively, never in a command or repository file.
4. Verify the column types and test ticket and appointment creation. Current
   unverified caller flows intentionally leave `user_id` NULL; they must not
   associate a Radius username by caller ID alone. Resume writes only after checks pass.

For rollback, do not blindly convert strings back to integers: non-numeric or
out-of-range usernames may be lost or coerced. Plan a tested recovery using a
backup or an explicit, reviewed mapping and account for writes since backup.
This migration does not add missing columns or reconcile other differences
between the initializer and `backend/sql/app_schema.sql`. In particular,
existing call-log schemas may differ; inspect and reconcile them separately.
No migration or restoration has been tested against a real database here.

## Automated integration check

The `MySQL integration` GitHub Actions job starts a disposable MySQL 8 service,
creates unique test databases, applies migration 001 to empty legacy-shaped test
columns, checks concurrent ticket creation, verifies unverified records are not linked,
and checks that the migrated column accepts a username in a disposable DB. It
cleans up databases it successfully created. The ordinary offline unit-test job
skips this test. This check does not replace testing a backup of your real schema,
data and dependencies, nor does it apply migrations to a deployment.

For local use, run only against a disposable, isolated MySQL server with a test
account authorized to create and drop databases. Set `MYSQL_INTEGRATION=1`,
`MYSQL_TEST_HOST`, `MYSQL_TEST_PORT`, `MYSQL_TEST_USER` and `MYSQL_TEST_PASSWORD`
in the process environment, then run
`python -m unittest discover -s backend/tests -p 'test_mysql_integration.py' -v`.
Do not point it at production or put real passwords in shell commands or files.
