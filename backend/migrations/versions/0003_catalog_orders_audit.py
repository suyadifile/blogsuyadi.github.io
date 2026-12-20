"""Create admin catalog, audit, orders and payment-event tables."""
from alembic import op
import sqlalchemy as sa

revision = "0003_catalog_orders_audit"
down_revision = "0002_admin_and_system_settings"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("catalog_products",
        sa.Column("id",sa.String(36),primary_key=True),
        sa.Column("slug",sa.String(100),nullable=False),
        sa.Column("name",sa.String(160),nullable=False),
        sa.Column("label",sa.String(120),nullable=False,server_default="PionPerkasa VPN"),
        sa.Column("description",sa.Text(),nullable=False,server_default=""),
        sa.Column("currency",sa.String(3),nullable=False,server_default="IDR"),
        sa.Column("price_minor",sa.BigInteger(),nullable=False),
        sa.Column("duration_days",sa.Integer(),nullable=False),
        sa.Column("features_json",sa.Text(),nullable=False,server_default="[]"),
        sa.Column("status",sa.String(24),nullable=False,server_default="draft"),
        sa.Column("sort_order",sa.Integer(),nullable=False,server_default="0"),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False),
        sa.Column("updated_at",sa.DateTime(timezone=True),nullable=False))
    op.create_index("ix_catalog_products_slug","catalog_products",["slug"],unique=True)
    op.create_index("ix_catalog_products_status","catalog_products",["status"])
    op.create_table("admin_audit_events",
        sa.Column("id",sa.String(36),primary_key=True),
        sa.Column("admin_id",sa.String(36),sa.ForeignKey("admin_users.id",ondelete="SET NULL"),nullable=True),
        sa.Column("action",sa.String(100),nullable=False),
        sa.Column("target_type",sa.String(80),nullable=False,server_default=""),
        sa.Column("target_id",sa.String(100),nullable=False,server_default=""),
        sa.Column("outcome",sa.String(24),nullable=False,server_default="success"),
        sa.Column("detail",sa.Text(),nullable=False,server_default=""),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False))
    for col in ["admin_id","action","created_at"]:
        op.create_index("ix_admin_audit_events_"+col,"admin_audit_events",[col])
    op.create_table("member_orders",
        sa.Column("id",sa.String(36),primary_key=True),
        sa.Column("member_id",sa.String(36),sa.ForeignKey("members.id",ondelete="RESTRICT"),nullable=False),
        sa.Column("product_id",sa.String(36),sa.ForeignKey("catalog_products.id",ondelete="RESTRICT"),nullable=False),
        sa.Column("order_number",sa.String(40),nullable=False),
        sa.Column("currency",sa.String(3),nullable=False),
        sa.Column("amount_minor",sa.BigInteger(),nullable=False),
        sa.Column("status",sa.String(32),nullable=False,server_default="pending_payment"),
        sa.Column("payment_reference",sa.String(160),nullable=True),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False),
        sa.Column("paid_at",sa.DateTime(timezone=True),nullable=True),
        sa.Column("provisioned_at",sa.DateTime(timezone=True),nullable=True))
    op.create_index("ix_member_orders_member_id","member_orders",["member_id"])
    op.create_index("ix_member_orders_product_id","member_orders",["product_id"])
    op.create_index("ix_member_orders_order_number","member_orders",["order_number"],unique=True)
    op.create_index("ix_member_orders_status","member_orders",["status"])
    op.create_table("payment_events",
        sa.Column("id",sa.String(36),primary_key=True),
        sa.Column("provider",sa.String(60),nullable=False),
        sa.Column("provider_event_id",sa.String(180),nullable=False),
        sa.Column("order_id",sa.String(36),sa.ForeignKey("member_orders.id",ondelete="RESTRICT"),nullable=False),
        sa.Column("event_type",sa.String(80),nullable=False),
        sa.Column("verified",sa.Boolean(),nullable=False,server_default=sa.false()),
        sa.Column("received_at",sa.DateTime(timezone=True),nullable=False),
        sa.Column("processed_at",sa.DateTime(timezone=True),nullable=True))
    op.create_index("ix_payment_events_provider","payment_events",["provider"])
    op.create_index("ix_payment_events_provider_event_id","payment_events",["provider_event_id"],unique=True)
    op.create_index("ix_payment_events_order_id","payment_events",["order_id"])

def downgrade():
    op.drop_table("payment_events")
    op.drop_table("member_orders")
    op.drop_table("admin_audit_events")
    op.drop_table("catalog_products")
