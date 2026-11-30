"""«Повідомити про наявність»: stock alerts."""
from alembic import op
import sqlalchemy as sa

revision = "b7d4e2a9c615"
down_revision = "ae02f39bd168"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "stock_alerts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("user_id", "product_id", name="uq_stock_alert_user_product"),
    )
    op.create_index("ix_stock_alerts_user_id", "stock_alerts", ["user_id"])
    op.create_index("ix_stock_alerts_pending", "stock_alerts", ["product_id", "notified_at"])


def downgrade():
    op.drop_index("ix_stock_alerts_pending", table_name="stock_alerts")
    op.drop_index("ix_stock_alerts_user_id", table_name="stock_alerts")
    op.drop_table("stock_alerts")
