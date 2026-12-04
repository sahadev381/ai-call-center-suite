-- Manual migration for legacy databases created by the former Python initializer.
-- Back up and test on a copy first. Select the application database explicitly
-- when running this file. See docs/database-migrations.md before applying.
ALTER TABLE tickets MODIFY COLUMN user_id VARCHAR(64) NULL;
ALTER TABLE appointments MODIFY COLUMN user_id VARCHAR(64) NULL;
ALTER TABLE call_logs MODIFY COLUMN user_id VARCHAR(64) NULL;
