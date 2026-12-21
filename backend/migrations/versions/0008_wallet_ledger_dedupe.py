"""prevent duplicate wallet ledger entries for the same business reference
Revision ID: 0008_wallet_ledger_dedupe
Revises: 0007_qris_topups
"""
from alembic import op

revision = "0008_wallet_ledger_dedupe"
down_revision = "0007_qris_topups"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index(
        "uq_wallet_ledger_kind_reference",
        "wallet_ledger",
        ["kind", "reference"],
        unique=True,
    )


def downgrade():
    op.drop_index("uq_wallet_ledger_kind_reference", table_name="wallet_ledger")
