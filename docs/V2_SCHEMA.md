# RoleLens AI v2 schema and ownership

Revision `0003` adds account ownership to the existing catalog and profile schema. Apply it to a separate development database for Step 1. Production and its guest demo remain on their existing release.

| Table | Purpose |
| --- | --- |
| `user_accounts` | Internal UUID, unique Google subject, candidate or admin role, active or disabled status |
| `user_profiles` | Existing profile with an optional, unique account foreign key |
| `saved_jobs` | One bookmark per account and catalog job |
| `job_applications` | One tracked application per account and job, with current status and timestamps |
| `conversations` | UUID for a conversation and its required account owner |
| `admin_audit_events` | Actor, optional target account, action, structured details, and event time |

Existing profiles keep a null account ID. The fictional profile stays unowned, and the guest reader continues to use its existing fixed-profile and synthetic-catalog policies. Preference history remains linked to a profile. Application status can be updated in place. Disable accounts to retain ownership and audit history. Foreign keys block deletion while references exist.

## Authorization for subsequent steps

- Resolve identity from the verified Google issuer and subject and use the internal account UUID. Neither email nor a client-provided account ID establishes ownership. Check account status on authenticated requests. Candidate actions derive their account and profile from the session. Provision admin access through a trusted administrative flow.
- Scope every candidate read and write to the account. Preference history inherits ownership through its profile. In the same transaction as each request, set the verified account ID locally on the PostgreSQL connection and apply explicit row-level policies for owned rows. Treat a missing account context as deny. Protect the account ID, Google subject, role, and account status from candidate updates. An ordinary shared app credential still trusts the backend to set the correct context.
- Authorize against the conversation row before reading or writing a checkpoint. Keep messages in the existing LangGraph checkpoint store. Use the conversation UUID with the authenticated account's server-selected profile to form the thread key. Give the checkpoint writer access only to its schema and keep checkpoint migration privileges with the migration identity. Existing local guest threads keep their original keys.
- Separate schema ownership and migrations, candidate requests, administrative operations, ingestion, checkpoint persistence, and the existing public reader. Candidate and admin runtime roles have no DDL or row-security bypass. Give admin flows only the grants required for their actions and record sensitive changes in the same transaction as an audit append. Runtime identities receive no audit update or delete privilege. Keep credentials and raw provider payloads out of audit details.

Step 1 defines data relationships and leaves v2 grants, row policies, OAuth, sessions, and new routes for subsequent work. Keep the v2 runtime inaccessible to public traffic until ownership checks and database policies are implemented and tested. The downgrade removes the v2 structures and their data. Use it only on a disposable database or after preserving v2 data.
