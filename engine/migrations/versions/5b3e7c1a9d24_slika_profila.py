"""Slika profila: users.image_id

Revision ID: 5b3e7c1a9d24
Revises: d0221eb2c8fb
Create Date: 2026-12-08 15:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '5b3e7c1a9d24'
down_revision = 'd0221eb2c8fb'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('image_id', sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            'fk_users_image_id_images', 'images', ['image_id'], ['id'], ondelete='SET NULL'
        )


def downgrade():
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_constraint('fk_users_image_id_images', type_='foreignkey')
        batch_op.drop_column('image_id')
