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

-- Reconcile grants after migrations, including objects created before the role.
REVOKE ALL PRIVILEGES ON worker_jobs FROM sfi_worker;
GRANT SELECT, UPDATE ON worker_jobs TO sfi_worker;

REVOKE ALL PRIVILEGES ON private_objects FROM sfi_worker;
GRANT SELECT ON private_objects TO sfi_worker;
GRANT UPDATE (deleted_at) ON private_objects TO sfi_worker;

REVOKE ALL PRIVILEGES ON pdf_extraction_results FROM sfi_worker;
GRANT INSERT ON pdf_extraction_results TO sfi_worker;

GRANT sfi_worker TO CURRENT_USER;
