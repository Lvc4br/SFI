-- Dedicated, non-login worker role. Provision after migrations as database owner.
-- The worker process receives credentials from deployment secret management, never this file.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sfi_worker') THEN
        CREATE ROLE sfi_worker
            NOLOGIN
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOINHERIT
            NOBYPASSRLS;
    END IF;
END
$$;

ALTER ROLE sfi_worker
    NOLOGIN
    NOSUPERUSER
    NOCREATEDB
    NOCREATEROLE
    NOINHERIT
    NOBYPASSRLS;

GRANT USAGE ON SCHEMA public TO sfi_worker;
GRANT SELECT, UPDATE ON worker_jobs TO sfi_worker;
GRANT SELECT ON private_objects TO sfi_worker;
GRANT sfi_worker TO CURRENT_USER;
