"""Initialize a new, isolated rolelens_demo database using its owner connection."""

import os
import subprocess
import sys
from pathlib import Path
from uuid import UUID

from psycopg import sql
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import PUBLIC_DATABASE, PUBLIC_READER, get_settings, public_demo_enabled
from app.db.session import get_engine
from app.models import UserProfile


def main() -> None:
    settings = get_settings()
    if public_demo_enabled() or settings.postgres_db != PUBLIC_DATABASE or settings.postgres_user == PUBLIC_READER:
        raise RuntimeError("Bootstrap requires the owner of a dedicated rolelens_demo database")
    profile = UUID(os.environ["ROLELENS_AGENT_DEMO_PROFILE_ID"])
    password = os.environ["ROLELENS_DEMO_READER_PASSWORD"]
    if len(password) < 20 or password == settings.postgres_password.get_secret_value():
        raise RuntimeError("Set a separate reader password of at least 20 characters")
    engine = get_engine()
    with engine.begin() as connection:
        if connection.scalar(text("SELECT current_database()")) != PUBLIC_DATABASE:
            raise RuntimeError("Unexpected database")
        if connection.scalar(text("SELECT EXISTS (SELECT FROM pg_roles WHERE rolname = 'rolelens_demo_reader')")):
            raise RuntimeError("The reader already exists. Use the initialized database")
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    for command in (("alembic", "upgrade", "head"), ("scripts.ingest_jobs",), ("scripts.embed_jobs", "--batch-size", "8")):
        subprocess.run([sys.executable, "-m", *command], check=True)

    with Session(engine) as session, session.begin():
        session.add(UserProfile(id=profile, preferred_roles=["AI Engineer", "Python Backend Engineer"],
                                candidate_skills=["fastapi", "langgraph", "postgresql", "python", "rag"],
                                constraints={"hard_constraints": {"employment_types": ["internship"]}}))
        session.flush()
        with session.connection().connection.driver_connection.cursor() as cursor:
            cursor.execute(sql.SQL("CREATE ROLE rolelens_demo_reader LOGIN NOINHERIT PASSWORD {}").format(sql.Literal(password)))
            cursor.execute(Path(__file__).with_name("public_reader.sql").read_text(encoding="utf-8"))
            cursor.execute(sql.SQL("""
                CREATE POLICY demo_profile ON public.user_profiles FOR SELECT TO rolelens_demo_reader
                USING (id = {}::uuid)
            """).format(sql.Literal(str(profile))))
    print("Public demo catalog, fictional profile and reader are ready.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"Demo database provisioning failed ({type(error).__name__}). Check the isolated database and setup variables.", file=sys.stderr)
        raise SystemExit(1) from None
