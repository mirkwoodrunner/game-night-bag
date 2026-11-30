"""Permanent bag: drop game nights, bag holds decks directly

Revision ID: b4c1d2e3f405
Revises: fece0b92edb4
Create Date: 2026-11-30

The bag_* tables and game.session_id were empty when this was written
(the night-based Bag page was never deployed), so nothing is carried over.
"""
from alembic import op
import sqlalchemy as sa

revision = "b4c1d2e3f405"
down_revision = "fece0b92edb4"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("game", schema=None) as batch_op:
        batch_op.drop_column("session_id")
    op.drop_table("bag_token_packed")
    op.drop_table("bag_deck")
    op.drop_table("bag_session")
    op.create_table(
        "bag_deck",
        sa.Column("deck_id", sa.Integer(), nullable=False),
        sa.Column("added_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["deck_id"], ["deck.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("deck_id"),
    )
    op.create_table(
        "bag_token_packed",
        sa.Column("token_oracle_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(["token_oracle_id"], ["token.oracle_id"]),
        sa.PrimaryKeyConstraint("token_oracle_id"),
    )


def downgrade():
    op.drop_table("bag_token_packed")
    op.drop_table("bag_deck")
    op.create_table(
        "bag_session",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "bag_deck",
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("deck_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["deck_id"], ["deck.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["session_id"], ["bag_session.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("session_id", "deck_id"),
    )
    op.create_table(
        "bag_token_packed",
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("token_oracle_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["bag_session.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["token_oracle_id"], ["token.oracle_id"]),
        sa.PrimaryKeyConstraint("session_id", "token_oracle_id"),
    )
    with op.batch_alter_table("game", schema=None) as batch_op:
        batch_op.add_column(sa.Column("session_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key("game_session_id_fkey", "bag_session", ["session_id"], ["id"], ondelete="SET NULL")
