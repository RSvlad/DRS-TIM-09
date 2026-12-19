"""Sacuvaj ulove kada neko pokusa da obrise lokaciju.

Revision ID: f4a90c31de27
Revises: e51bc438d229
Create Date: 2026-12-17 17:00:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = 'f4a90c31de27'
down_revision = 'e51bc438d229'
branch_labels = None
depends_on = None


def _location_foreign_key_name():
    inspector = sa.inspect(op.get_bind())
    for foreign_key in inspector.get_foreign_keys('catches'):
        if foreign_key['constrained_columns'] == ['location_id']:
            return foreign_key['name']
    raise RuntimeError('Spoljni kljuc catches.location_id nije pronadjen.')


def _replace_location_foreign_key(ondelete):
    old_name = _location_foreign_key_name()
    with op.batch_alter_table('catches') as batch_op:
        batch_op.drop_constraint(old_name, type_='foreignkey')
        batch_op.create_foreign_key(
            None, 'locations', ['location_id'], ['id'], ondelete=ondelete
        )


def upgrade():
    _replace_location_foreign_key('RESTRICT')


def downgrade():
    _replace_location_foreign_key('CASCADE')
