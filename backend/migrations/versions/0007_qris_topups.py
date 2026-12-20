"""manual QRIS topup requests and admin review
Revision ID: 0007_qris_topups
Revises: 0006_payment_wallet
"""
from alembic import op
import sqlalchemy as sa
revision="0007_qris_topups"
down_revision="0006_payment_wallet"
branch_labels=None
depends_on=None
def upgrade():
    op.create_table("qris_topups",sa.Column("id",sa.String(36),primary_key=True),sa.Column("member_id",sa.String(36),sa.ForeignKey("members.id"),nullable=False),sa.Column("amount",sa.Integer(),nullable=False),sa.Column("payer_name",sa.String(120),nullable=False),sa.Column("reference_note",sa.String(160),nullable=False),sa.Column("proof_url",sa.Text(),nullable=True),sa.Column("status",sa.String(24),nullable=False,server_default="pending"),sa.Column("admin_note",sa.String(500),nullable=False,server_default=""),sa.Column("reviewed_by",sa.String(320),nullable=True),sa.Column("created_at",sa.DateTime(timezone=True),nullable=False),sa.Column("reviewed_at",sa.DateTime(timezone=True),nullable=True))
    op.create_index("ix_qris_topups_member_id","qris_topups",["member_id"]);op.create_index("ix_qris_topups_status","qris_topups",["status"])
def downgrade(): op.drop_table("qris_topups")
