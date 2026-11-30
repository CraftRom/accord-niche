"""Product reviews with moderation; review publishing mode."""
from alembic import op
import sqlalchemy as sa

revision = "c3e8f1a5d924"
down_revision = "b7d4e2a9c615"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "product_reviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("author_name", sa.String(120), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("longevity", sa.Integer(), nullable=True),
        sa.Column("sillage", sa.Integer(), nullable=True),
        sa.Column("body", sa.String(2000), server_default="", nullable=False),
        sa.Column("verified", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("status", sa.String(16), server_default="pending", nullable=False),
        sa.Column("flags", sa.String(64), server_default="", nullable=False),
        sa.Column("moderation_note", sa.String(300), server_default="", nullable=False),
        sa.Column("moderated_by", sa.String(64), nullable=True),
        sa.Column("moderated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reply", sa.String(1000), server_default="", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_product_reviews_user_id", "product_reviews", ["user_id"])
    op.create_index("ix_product_reviews_public", "product_reviews", ["product_id", "status", "id"])
    op.create_index("ix_product_reviews_moderation", "product_reviews", ["status", "created_at", "id"])
    op.add_column("blog_moderation_settings",
                  sa.Column("review_mode", sa.String(16), server_default="manual", nullable=False))


def downgrade():
    op.drop_column("blog_moderation_settings", "review_mode")
    op.drop_index("ix_product_reviews_moderation", table_name="product_reviews")
    op.drop_index("ix_product_reviews_public", table_name="product_reviews")
    op.drop_index("ix_product_reviews_user_id", table_name="product_reviews")
    op.drop_table("product_reviews")
