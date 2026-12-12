-- The image's postgres superuser remains separate from the application account.
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS hstore;
DO $$
BEGIN
    EXECUTE format('CREATE ROLE chirpstack LOGIN PASSWORD %L',
                   trim(pg_read_file('/run/secrets/db-password')));
END $$;
ALTER SCHEMA public OWNER TO chirpstack;
