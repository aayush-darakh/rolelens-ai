"""Promote an existing verified account through the dedicated operator login."""

import argparse
import os
from uuid import UUID

from psycopg import Error, connect

from app.core.config import Settings


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--account-id", type=UUID)
    target.add_argument("--google-subject")
    args = parser.parse_args()

    password = os.environ.get("ROLELENS_ADMIN_OPERATOR_DB_PASSWORD")
    if not password:
        parser.exit(1, "Administrator operator credential is required.\n")
    url = Settings(postgres_user="rolelens_admin_operator", postgres_password=password).database_url
    kwargs = url.translate_connect_args(username="user", database="dbname")
    try:
        with connect(**kwargs, **url.query, connect_timeout=5) as db:
            promoted = db.execute("SELECT rolelens_private.promote_admin(%s::uuid, %s::text)",
                                  (args.account_id, args.google_subject)).fetchone()[0]
    except Error:
        parser.exit(1, "Administrator provisioning failed.\n")
    if promoted is None:
        parser.exit(1, "No active candidate matched the identifier.\n")
    print(f"Promoted account {promoted}. A new sign-in is required.")


if __name__ == "__main__":
    main()
