"""Add event evidence storage metadata

Revision ID: 0002_event_evidence
Revises: 0001_initial_schema
Create Date: 2026-12-15
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0002_event_evidence"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "event_evidence",
        sa.Column("evidence_id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("storage_path", sa.String(length=500), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["event_id"], ["events.event_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["session_id"], ["sessions.session_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("evidence_id"),
        sa.UniqueConstraint("event_id"),
    )
    op.create_index("ix_event_evidence_event_id", "event_evidence", ["event_id"], unique=True)
    op.create_index("ix_event_evidence_session_id", "event_evidence", ["session_id"])


def downgrade() -> None:
    op.drop_index("ix_event_evidence_session_id", table_name="event_evidence")
    op.drop_index("ix_event_evidence_event_id", table_name="event_evidence")
    op.drop_table("event_evidence")
