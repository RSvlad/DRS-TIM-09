"""Zahtev za ulogu autora: tabela role_requests

Revision ID: 7c4f2a8e1b36
Revises: 5b3e7c1a9d24
Create Date: 2026-12-09 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '7c4f2a8e1b36'
down_revision = '5b3e7c1a9d24'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('role_requests',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('status', sa.Enum('pending', 'approved', 'rejected', name='role_request_status', native_enum=False, length=20), nullable=False),
    sa.Column('rejection_reason', sa.Text(), nullable=True),
    sa.Column('decided_by_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['decided_by_id'], ['users.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_role_requests_user_id', 'role_requests', ['user_id'], unique=False)
    # Najvise jedan zahtev na cekanju po korisniku.
    op.create_index(
        'uq_role_requests_user_pending', 'role_requests', ['user_id'], unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )


def downgrade():
    op.drop_index('uq_role_requests_user_pending', table_name='role_requests')
    op.drop_index('ix_role_requests_user_id', table_name='role_requests')
    op.drop_table('role_requests')
