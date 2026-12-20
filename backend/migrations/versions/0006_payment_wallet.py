"""payment intents, provider event dedupe and wallet ledger
Revision ID: 0006_payment_wallet
Revises: 0005_login_throttles
"""
from alembic import op
import sqlalchemy as sa
revision = "0006_payment_wallet"
down_revision = "0005_login_throttles"
branch_labels = None
depends_on = None
def upgrade():
    op.create_table("payment_intents",sa.Column("id",sa.String(36),primary_key=True),sa.Column("order_id",sa.String(36),sa.ForeignKey("member_orders.id"),nullable=False),sa.Column("member_id",sa.String(36),sa.ForeignKey("members.id"),nullable=False),sa.Column("provider",sa.String(32),nullable=False),sa.Column("provider_reference",sa.String(160),nullable=True),sa.Column("amount",sa.Integer(),nullable=False),sa.Column("currency",sa.String(3),nullable=False),sa.Column("status",sa.String(24),nullable=False,server_default="pending"),sa.Column("checkout_url",sa.Text(),nullable=True),sa.Column("expires_at",sa.DateTime(timezone=True),nullable=False),sa.Column("created_at",sa.DateTime(timezone=True),nullable=False),sa.Column("paid_at",sa.DateTime(timezone=True),nullable=True))
    for col in ("order_id","member_id","provider_reference","status","expires_at"): op.create_index("ix_payment_intents_"+col,"payment_intents",[col])
    op.create_table("payment_events",sa.Column("id",sa.String(36),primary_key=True),sa.Column("provider",sa.String(32),nullable=False),sa.Column("event_id",sa.String(160),nullable=False),sa.Column("payment_intent_id",sa.String(36),sa.ForeignKey("payment_intents.id"),nullable=False),sa.Column("payload_digest",sa.String(64),nullable=False),sa.Column("received_at",sa.DateTime(timezone=True),nullable=False),sa.UniqueConstraint("provider","event_id",name="uq_payment_event_provider_event"))
    op.create_index("ix_payment_events_payment_intent_id","payment_events",["payment_intent_id"])
    op.create_table("wallet_ledger",sa.Column("id",sa.String(36),primary_key=True),sa.Column("member_id",sa.String(36),sa.ForeignKey("members.id"),nullable=False),sa.Column("amount_delta",sa.Integer(),nullable=False),sa.Column("currency",sa.String(3),nullable=False,server_default="IDR"),sa.Column("kind",sa.String(32),nullable=False),sa.Column("reference",sa.String(160),nullable=False),sa.Column("created_at",sa.DateTime(timezone=True),nullable=False))
    op.create_index("ix_wallet_ledger_member_id","wallet_ledger",["member_id"]); op.create_index("ix_wallet_ledger_reference","wallet_ledger",["reference"])
def downgrade():
    op.drop_table("wallet_ledger"); op.drop_table("payment_events"); op.drop_table("payment_intents")
