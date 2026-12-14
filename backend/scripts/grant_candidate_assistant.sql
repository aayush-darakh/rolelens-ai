-- Revision 0007 grants these privileges on an already provisioned database.
-- Fresh installations apply the same grants after creating the checkpoint login.
DO $$
DECLARE
    owned_scope constant text := 'account_id = (SELECT rolelens_private.account_id())
        AND (SELECT rolelens_private.active_role(''candidate''))';
BEGIN
    IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'rolelens_checkpoint')
       AND EXISTS (SELECT FROM information_schema.columns WHERE table_schema = 'public'
                   AND table_name = 'conversations' AND column_name = 'title') THEN
        GRANT SELECT, INSERT (account_id),
            UPDATE (preferred_roles, candidate_skills, location_preferences, work_mode_preferences, constraints, updated_at)
            ON public.user_profiles TO rolelens_checkpoint;
        GRANT SELECT, INSERT (id, account_id), UPDATE (title, updated_at), DELETE
            ON public.conversations TO rolelens_checkpoint;
        GRANT SELECT (id), INSERT (user_profile_id, changed_field, previous_value, new_value, changed_at)
            ON public.preference_events TO rolelens_checkpoint;
        GRANT SELECT ON public.jobs TO rolelens_checkpoint;
        EXECUTE format('CREATE POLICY v2_assistant_profile_write ON public.user_profiles FOR ALL TO rolelens_checkpoint
            USING (%s) WITH CHECK (%s)', owned_scope, owned_scope);
        EXECUTE format('CREATE POLICY v2_assistant_conversation_write ON public.conversations FOR ALL TO rolelens_checkpoint
            USING (%s) WITH CHECK (%s)', owned_scope, owned_scope);
        CREATE POLICY v2_assistant_preference_events ON public.preference_events FOR ALL TO rolelens_checkpoint
            USING (EXISTS (SELECT FROM public.user_profiles WHERE id = user_profile_id))
            WITH CHECK (EXISTS (SELECT FROM public.user_profiles WHERE id = user_profile_id));
        CREATE POLICY v2_assistant_catalog ON public.jobs FOR SELECT TO rolelens_checkpoint
            USING ((SELECT rolelens_private.active_role('candidate')));
    END IF;
END
$$;
