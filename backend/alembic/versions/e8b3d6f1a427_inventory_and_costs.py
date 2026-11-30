"""Millilitre inventory per aroma, unit costs and the cost of sold items."""
from alembic import op
import sqlalchemy as sa

revision = "e8b3d6f1a427"
down_revision = "d5a2c7e9f318"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("products", sa.Column("cost_price", sa.Numeric(12, 2), nullable=True))
    op.add_column("products", sa.Column("packaging_cost", sa.Numeric(12, 2), nullable=True))
    op.add_column("order_items", sa.Column("unit_cost", sa.Numeric(12, 2), nullable=True))
    op.create_table(
        "aroma_inventory",
        sa.Column("aroma_key", sa.String(255), primary_key=True),
        sa.Column("ml", sa.Integer(), server_default="0", nullable=False),
        sa.Column("cost_per_ml", sa.Numeric(12, 4), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "inventory_moves",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("aroma_key", sa.String(255), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("ml", sa.Integer(), nullable=False),
        sa.Column("cost", sa.Numeric(12, 2), nullable=True),
        sa.Column("label", sa.String(200), server_default="", nullable=False),
        sa.Column("actor", sa.String(64), server_default="", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_inventory_moves_aroma", "inventory_moves", ["aroma_key", "id"])


def downgrade():
    op.drop_index("ix_inventory_moves_aroma", table_name="inventory_moves")
    op.drop_table("inventory_moves")
    op.drop_table("aroma_inventory")
    op.drop_column("order_items", "unit_cost")
    op.drop_column("products", "packaging_cost")
    op.drop_column("products", "cost_price")
