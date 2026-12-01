"""Drop hidden and hand-added deck tokens: a deck's tokens are exactly what its cards make

Revision ID: d1e2f3a4b5c6
Revises: c7d8e9f0a1b2
Create Date: 2026-12-01

Tokens no card makes any more (hand-added ones, and hidden ones kept after their card left) are deleted.
Hidden tokens that a card still makes show again.
The downgrade brings the columns back as False, so what was hidden or added by hand is not restored.
"""
from alembic import op
import sqlalchemy as sa

revision = "d1e2f3a4b5c6"
down_revision = "c7d8e9f0a1b2"
branch_labels = None
depends_on = None


def upgrade():
    deck_token = sa.table("deck_token", sa.column("source_cards", sa.JSON()))
    # A token no card makes has an empty source list. Compared as text so it works on SQLite and Postgres.
    op.execute(deck_token.delete().where(sa.cast(deck_token.c.source_cards, sa.Text()).in_(["[]", "null"])))
    with op.batch_alter_table("deck_token", schema=None) as batch_op:
        batch_op.drop_column("hidden")
        batch_op.drop_column("manual")


def downgrade():
    with op.batch_alter_table("deck_token", schema=None) as batch_op:
        batch_op.add_column(sa.Column("manual", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch_op.add_column(sa.Column("hidden", sa.Boolean(), nullable=False, server_default=sa.false()))
