"""Token.creates: tokens a token makes, like Treasure from The Initiative

Revision ID: c7d8e9f0a1b2
Revises: b4c1d2e3f405
Create Date: 2026-11-30

Starts empty (NULL means not checked yet). Each deck's next re-lookup or sync fills it in.
"""
from alembic import op
import sqlalchemy as sa

revision = "c7d8e9f0a1b2"
down_revision = "b4c1d2e3f405"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("token", schema=None) as batch_op:
        batch_op.add_column(sa.Column("creates", sa.JSON(), nullable=True))


def downgrade():
    with op.batch_alter_table("token", schema=None) as batch_op:
        batch_op.drop_column("creates")
