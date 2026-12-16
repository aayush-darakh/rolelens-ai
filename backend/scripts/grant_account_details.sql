DO $$ BEGIN
    IF to_regprocedure('rolelens_private.read_account_details(uuid)') IS NOT NULL
        AND EXISTS (SELECT FROM pg_roles WHERE rolname = 'rolelens_account_auth') THEN
        GRANT USAGE ON SCHEMA rolelens_private TO rolelens_account_auth;
        GRANT EXECUTE ON FUNCTION rolelens_private.read_account_details(uuid),
            rolelens_private.write_account_details(uuid, text, text, date) TO rolelens_account_auth;
    END IF;
END $$;
