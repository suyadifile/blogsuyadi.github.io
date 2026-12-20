"""Add immutable product terms snapshot and member order idempotency key."""
from alembic import op
import sqlalchemy as sa

revision = "0005_order_snapshot_idempotency"
down_revision = "0004_persistent_rate_limits"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("member_orders", sa.Column("product_snapshot_json", sa.Text(), nullable=False, server_default="{}"))
    op.add_column("member_orders", sa.Column("idempotency_key_digest", sa.String(64), nullable=True))
    op.create_index("ix_member_orders_member_id_idempotency", "member_orders", ["member_id", "idempotency_key_digest"], unique=True)

def downgrade():
    op.drop_index("ix_member_orders_member_id_idempotency", table_name="member_orders")
    op.drop_column("member_orders", "idempotency_key_digest")
    op.drop_column("member_orders", "product_snapshot_json")
