-- Provision the non-login runtime role for SFI.
-- Execute as the database owner/administrator after migrations.
-- The application uses SET LOCAL ROLE sfi_runtime for every transaction.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sfi_runtime') THEN
        CREATE ROLE sfi_runtime
            NOLOGIN
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOINHERIT;
    END IF;
END
$$;

ALTER ROLE sfi_runtime
    NOLOGIN
    NOSUPERUSER
    NOCREATEDB
    NOCREATEROLE
    NOINHERIT;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sfi_runtime' AND rolbypassrls) THEN
        RAISE EXCEPTION 'sfi_runtime must not have BYPASSRLS';
    END IF;
END
$$;

GRANT USAGE ON SCHEMA public TO sfi_runtime;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO sfi_runtime;

ALTER DEFAULT PRIVILEGES FOR ROLE sfi_owner IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO sfi_runtime;

GRANT sfi_runtime TO sfi_owner;
