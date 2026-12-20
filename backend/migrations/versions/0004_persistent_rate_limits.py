"""Add persistent fixed-window rate limiting buckets."""
from alembic import op
import sqlalchemy as sa

revision = "0004_persistent_rate_limits"
down_revision = "0003_catalog_orders_audit"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("rate_limit_buckets",
        sa.Column("bucket_key", sa.String(64), nullable=False),
        sa.Column("scope", sa.String(80), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("bucket_key", "scope", "window_start", name="pk_rate_limit_buckets"))
    op.create_index("ix_rate_limit_buckets_updated_at", "rate_limit_buckets", ["updated_at"])

def downgrade():
    op.drop_index("ix_rate_limit_buckets_updated_at", table_name="rate_limit_buckets")
    op.drop_table("rate_limit_buckets")
