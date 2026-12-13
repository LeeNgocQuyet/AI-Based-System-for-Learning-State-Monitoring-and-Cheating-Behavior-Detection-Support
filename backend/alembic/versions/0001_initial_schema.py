"""Initial PostgreSQL schema from database/schema-v1.sql

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-14
"""
from __future__ import annotations

from pathlib import Path

from alembic import op
import sqlalchemy as sa

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "users" in inspector.get_table_names():
        return

    schema_path = Path(__file__).resolve().parents[2] / "database" / "schema-v1.sql"
    sql_text = schema_path.read_text(encoding="utf-8")
    # schema-v1.sql wraps DDL in BEGIN;/COMMIT;; strip outer transaction markers inside Alembic's transaction.
    cleaned_lines = [
        line for line in sql_text.splitlines()
        if line.strip().upper() not in {"BEGIN;", "COMMIT;"}
    ]
    cleaned_sql = "\n".join(cleaned_lines)
    bind.exec_driver_sql(cleaned_sql)


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS refresh_tokens CASCADE;
        DROP TABLE IF EXISTS instructor_session_access CASCADE;
        DROP TABLE IF EXISTS events CASCADE;
        DROP TABLE IF EXISTS sessions CASCADE;
        DROP TABLE IF EXISTS users CASCADE;
        """
    )
