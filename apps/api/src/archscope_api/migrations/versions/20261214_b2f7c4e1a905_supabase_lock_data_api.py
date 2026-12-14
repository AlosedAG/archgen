"""Supabase: keep the tables out of its automatic REST API

Supabase publishes the ``public`` schema through its Data API to the
``anon`` and ``authenticated`` roles, whose key is public by design. The
app never uses that API (it connects as the database owner), so those
roles get no access to any table, now or later, and row-level security is
switched on as a second lock. The owner isn't subject to row-level
security, so the app works as before. Does nothing on databases without
those roles (SQLite, plain PostgreSQL).

Revision ID: b2f7c4e1a905
Revises: 5a9e3c1b7d24
Create Date: 2026-12-14 13:20:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "b2f7c4e1a905"
down_revision = "5a9e3c1b7d24"
branch_labels = None
depends_on = None

_ROLES = "anon, authenticated"


def _is_supabase() -> bool:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return False
    found = bind.execute(sa.text("select count(*) from pg_roles where rolname in ('anon', 'authenticated')")).scalar()
    return found == 2


def upgrade() -> None:
    if not _is_supabase():
        return
    for kind in ("TABLES", "SEQUENCES", "FUNCTIONS"):
        op.execute(f"REVOKE ALL ON ALL {kind} IN SCHEMA public FROM {_ROLES}")
        op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON {kind} FROM {_ROLES}")
    tables = op.get_bind().execute(sa.text("select tablename from pg_tables where schemaname = 'public'")).scalars()
    for table in tables:
        op.execute(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    # Re-opening the tables to Supabase's public API is never wanted.
    pass
