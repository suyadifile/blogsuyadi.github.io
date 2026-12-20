"""Add catalog packages and member order requests."""
from alembic import op
import sqlalchemy as sa

revision = "0004_catalog_orders"
down_revision = "0003_system_settings_audit"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("catalog_packages",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("price_amount", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="IDR"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_catalog_packages_active", "catalog_packages", ["active"])
    op.create_table("member_orders",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("member_id", sa.String(36), sa.ForeignKey("members.id", ondelete="CASCADE"), nullable=False),
        sa.Column("package_id", sa.String(36), sa.ForeignKey("catalog_packages.id"), nullable=False),
        sa.Column("order_type", sa.String(24), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("package_name_snapshot", sa.String(80), nullable=False),
        sa.Column("price_amount_snapshot", sa.Integer(), nullable=False),
        sa.Column("currency_snapshot", sa.String(3), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_member_orders_member_id", "member_orders", ["member_id"])
    op.create_index("ix_member_orders_package_id", "member_orders", ["package_id"])
    op.create_index("ix_member_orders_status", "member_orders", ["status"])

def downgrade():
    op.drop_table("member_orders")
    op.drop_table("catalog_packages")
