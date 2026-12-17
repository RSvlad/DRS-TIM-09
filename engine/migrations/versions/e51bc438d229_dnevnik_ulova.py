"""Dnevnik ulova

Revision ID: e51bc438d229
Revises: a3c91f5e7d20
Create Date: 2026-12-17 12:00:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = 'e51bc438d229'
down_revision = 'a3c91f5e7d20'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'catches',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('location_id', sa.Integer(), nullable=False),
        sa.Column('species_id', sa.Integer(), nullable=False),
        sa.Column('weight_kg', sa.Float(precision=53), nullable=False),
        sa.Column('length_cm', sa.Float(precision=53), nullable=False),
        sa.Column('caught_at', sa.Date(), nullable=False),
        sa.Column('image_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['image_id'], ['images.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['location_id'], ['locations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['species_id'], ['fish_species.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_catches_user_id', 'catches', ['user_id'], unique=False)
    op.create_index('ix_catches_location_id', 'catches', ['location_id'], unique=False)
    op.create_index('ix_catches_species_id', 'catches', ['species_id'], unique=False)


def downgrade():
    op.drop_index('ix_catches_species_id', table_name='catches')
    op.drop_index('ix_catches_location_id', table_name='catches')
    op.drop_index('ix_catches_user_id', table_name='catches')
    op.drop_table('catches')
