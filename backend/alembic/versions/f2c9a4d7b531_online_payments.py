"""Online card payments (LiqPay, WayForPay, plata by mono)."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "f2c9a4d7b531"
down_revision = "e8b3d6f1a427"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "payments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(16), nullable=False),
        sa.Column("reference", sa.String(64), nullable=False, unique=True),
        sa.Column("invoice_id", sa.String(128), server_default="", nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), server_default="UAH", nullable=False),
        sa.Column("status", sa.String(16), server_default="created", nullable=False),
        sa.Column("page_url", sa.String(1024), server_default="", nullable=False),
        sa.Column("details", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_payments_order", "payments", ["order_id", "id"])


def downgrade():
    op.drop_index("ix_payments_order", table_name="payments")
    op.drop_table("payments")
