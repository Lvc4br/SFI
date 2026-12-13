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
END;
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

-- The private-object table is introduced by a later migration; tolerate either merge order.
DO $$
BEGIN
    IF to_regclass('public.private_objects') IS NOT NULL THEN
        EXECUTE 'GRANT SELECT ON public.private_objects TO sfi_worker';
        EXECUTE 'GRANT UPDATE (deleted_at) ON public.private_objects TO sfi_worker';
    END IF;
    IF to_regclass('public.pdf_extraction_results') IS NOT NULL THEN
        EXECUTE 'GRANT INSERT ON public.pdf_extraction_results TO sfi_worker';
    END IF;
END;
$$;

GRANT sfi_worker TO CURRENT_USER;
