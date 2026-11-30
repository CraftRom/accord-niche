"""Aroma character (seasons, time of day, longevity, sillage) and photo gallery."""
from alembic import op
import sqlalchemy as sa

revision = "d5a2c7e9f318"
down_revision = "c3e8f1a5d924"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("products", sa.Column("seasons", sa.String(40), server_default="", nullable=False))
    op.add_column("products", sa.Column("day_time", sa.String(20), server_default="", nullable=False))
    op.add_column("products", sa.Column("longevity", sa.Integer(), nullable=True))
    op.add_column("products", sa.Column("sillage", sa.Integer(), nullable=True))
    op.add_column("products", sa.Column("gallery", sa.Text(), server_default="", nullable=False))


def downgrade():
    for name in ("gallery", "sillage", "longevity", "day_time", "seasons"):
        op.drop_column("products", name)
