DO $$ BEGIN
    IF to_regprocedure('rolelens_private.erase_candidate(uuid)') IS NOT NULL THEN
        IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'rolelens_candidate') THEN
            GRANT EXECUTE ON FUNCTION rolelens_private.erase_candidate(uuid) TO rolelens_candidate;
        END IF;
        IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'rolelens_checkpoint') THEN
            GRANT EXECUTE ON FUNCTION rolelens_private.lock_checkpoint_account() TO rolelens_checkpoint;
        END IF;
    END IF;
END $$;
