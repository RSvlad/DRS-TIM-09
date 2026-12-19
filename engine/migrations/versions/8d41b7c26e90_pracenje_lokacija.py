"""Pracenje lokacija

Revision ID: 8d41b7c26e90
Revises: a3c91f5e7d20
"""
from alembic import op
import sqlalchemy as sa

revision = "8d41b7c26e90"
down_revision = "a3c91f5e7d20"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "location_follows",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("location_id", sa.Integer(), sa.ForeignKey("locations.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_location_follows_location_id", "location_follows", ["location_id"])


def downgrade():
    op.drop_index("ix_location_follows_location_id", table_name="location_follows")
    op.drop_table("location_follows")
