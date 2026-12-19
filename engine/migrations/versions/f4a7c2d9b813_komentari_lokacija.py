"""Komentari na lokacije: tabela location_comments

Revision ID: f4a7c2d9b813
Revises: b6d3a9f2c571
Create Date: 2026-12-19 18:00:00.000000

Bez nicega vezanog za PostgreSQL, da radi i na MySQL-u.
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'f4a7c2d9b813'
down_revision = 'b6d3a9f2c571'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('location_comments',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('location_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('title', sa.String(length=150), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('image_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.ForeignKeyConstraint(['image_id'], ['images.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['location_id'], ['locations.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_location_comments_location_created', 'location_comments', ['location_id', 'created_at'], unique=False)
    op.create_index('ix_location_comments_user_id', 'location_comments', ['user_id'], unique=False)


def downgrade():
    op.drop_index('ix_location_comments_user_id', table_name='location_comments')
    op.drop_index('ix_location_comments_location_created', table_name='location_comments')
    op.drop_table('location_comments')
