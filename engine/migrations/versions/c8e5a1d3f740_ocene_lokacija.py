"""Ocene lokacija: tabela location_ratings

Revision ID: c8e5a1d3f740
Revises: a3c91f5e7d20
Create Date: 2026-12-15 12:00:00.000000

Bez nicega vezanog za PostgreSQL, da radi i na MySQL-u.
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'c8e5a1d3f740'
down_revision = 'a3c91f5e7d20'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('location_ratings',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('location_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('value', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.CheckConstraint('value BETWEEN 1 AND 5', name='ck_location_ratings_value'),
    sa.ForeignKeyConstraint(['location_id'], ['locations.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('location_id', 'user_id', name='uq_location_ratings_location_user')
    )
    op.create_index('ix_location_ratings_user_id', 'location_ratings', ['user_id'], unique=False)


def downgrade():
    op.drop_index('ix_location_ratings_user_id', table_name='location_ratings')
    op.drop_table('location_ratings')
