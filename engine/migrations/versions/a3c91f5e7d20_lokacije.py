"""Ribolovne lokacije: tabele fish_species, locations i location_fish

Revision ID: a3c91f5e7d20
Revises: 7c4f2a8e1b36
Create Date: 2026-12-11 12:00:00.000000

Bez nicega vezanog za PostgreSQL (nema ARRAY/JSONB ni nativnih enum-a; vreme se postavlja preko sa.func.now(),
a ne preko PostgreSQL-ovog now() izraza napisanog u koloni), da radi i na MySQL-u.
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'a3c91f5e7d20'
down_revision = '7c4f2a8e1b36'
branch_labels = None
depends_on = None

# Pocetni sifarnik; isti spisak je u app/models/location.py (FISH_SPECIES).
# Migracija namerno ne uvozi aplikaciju, pa je spisak ovde prepisan.
FISH_SPECIES = (
    "saran", "som", "smudj", "stuka", "pastrmka", "klen", "deverika",
    "babuska", "bucov", "grgec", "keciga", "linjak", "mrena", "amur",
)


def upgrade():
    species = op.create_table('fish_species',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=50), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('name')
    )
    op.bulk_insert(species, [{'name': name} for name in FISH_SPECIES])

    op.create_table('locations',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('author_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=150), nullable=False),
    sa.Column('latitude', sa.Float(precision=53), nullable=False),
    sa.Column('longitude', sa.Float(precision=53), nullable=False),
    sa.Column('water_type', sa.String(length=20), nullable=False),
    sa.Column('season', sa.String(length=20), nullable=False),
    sa.Column('time_of_day', sa.String(length=20), nullable=False),
    sa.Column('trip_duration_hours', sa.Integer(), nullable=False),
    sa.Column('difficulty', sa.String(length=20), nullable=False),
    sa.Column('recommended_anglers', sa.Integer(), nullable=False),
    sa.Column('equipment', sa.Text(), nullable=False),
    sa.Column('technique', sa.Text(), nullable=False),
    sa.Column('is_night_fishing', sa.Boolean(), nullable=False),
    sa.Column('is_free', sa.Boolean(), nullable=False),
    sa.Column('kid_friendly', sa.Boolean(), nullable=False),
    sa.Column('permit_required', sa.Boolean(), nullable=False),
    sa.Column('image_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.ForeignKeyConstraint(['author_id'], ['users.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['image_id'], ['images.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_locations_author_id', 'locations', ['author_id'], unique=False)

    op.create_table('location_fish',
    sa.Column('location_id', sa.Integer(), nullable=False),
    sa.Column('species_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['location_id'], ['locations.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['species_id'], ['fish_species.id']),
    sa.PrimaryKeyConstraint('location_id', 'species_id')
    )


def downgrade():
    op.drop_table('location_fish')
    op.drop_index('ix_locations_author_id', table_name='locations')
    op.drop_table('locations')
    op.drop_table('fish_species')
