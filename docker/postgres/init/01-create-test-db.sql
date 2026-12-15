-- Runs once, the first time the pgdata volume is created (docker-entrypoint-initdb.d), as
-- POSTGRES_USER, who therefore owns it. A throwaway database for the test suite
-- (TEST_DATABASE_URL); the tests drop and recreate its schema on every run.
CREATE DATABASE cv_agent_test;
