-- Run once in Supabase: SQL Editor > New query > paste > Run.
-- 1) A separate database user for the app. It is NOT a superuser and does NOT bypass row-level security,
--    so every garage only sees its own data. Replace the password with a long random one before running.
CREATE ROLE autocheck_app LOGIN PASSWORD 'CHANGE-THIS-TO-A-LONG-RANDOM-PASSWORD' NOSUPERUSER NOBYPASSRLS NOCREATEROLE NOCREATEDB;
GRANT autocheck_app TO postgres;  -- Supabase's admin user is not a superuser: it needs this to create the schema below
CREATE SCHEMA IF NOT EXISTS autocheck AUTHORIZATION autocheck_app;
ALTER ROLE autocheck_app SET search_path = autocheck;

-- 2) A private bucket for the uploaded documents (never public).
INSERT INTO storage.buckets (id, name, public) VALUES ('vehicle-documents', 'vehicle-documents', false)
ON CONFLICT (id) DO NOTHING;
