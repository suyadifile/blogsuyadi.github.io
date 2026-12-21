"""add durable provisioning jobs
Revision ID: 0009_provisioning_jobs
Revises: 0008_wallet_ledger_dedupe
"""
from alembic import op
import sqlalchemy as sa

revision = "0009_provisioning_jobs"
down_revision = "0008_wallet_ledger_dedupe"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "provisioning_jobs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("order_id", sa.String(length=36), sa.ForeignKey("member_orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="queued"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_provisioning_jobs_order_id", "provisioning_jobs", ["order_id"], unique=True)
    op.create_index("ix_provisioning_jobs_status", "provisioning_jobs", ["status"], unique=False)


def downgrade():
    op.drop_index("ix_provisioning_jobs_status", table_name="provisioning_jobs")
    op.drop_index("ix_provisioning_jobs_order_id", table_name="provisioning_jobs")
    op.drop_table("provisioning_jobs")
