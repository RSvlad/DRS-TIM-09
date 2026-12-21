"""Omiljene lokacije: tabela location_favorites

Revision ID: e1f6b2c4a905
Revises: c8e5a1d3f740
Create Date: 2026-12-18 21:00:00.000000

Bez nicega vezanog za PostgreSQL, da radi i na MySQL-u.
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'e1f6b2c4a905'
down_revision = 'c8e5a1d3f740'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('location_favorites',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('location_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.ForeignKeyConstraint(['location_id'], ['locations.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('location_id', 'user_id', name='uq_location_favorites_location_user')
    )
    op.create_index('ix_location_favorites_user_id', 'location_favorites', ['user_id'], unique=False)


def downgrade():
    op.drop_index('ix_location_favorites_user_id', table_name='location_favorites')
    op.drop_table('location_favorites')
