"""Add persistent login throttling counters."""
from alembic import op
import sqlalchemy as sa

revision = "0005_login_throttles"
down_revision = "0004_catalog_orders"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("login_throttles",
        sa.Column("key_hash", sa.String(64), primary_key=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("blocked_until", sa.DateTime(timezone=True), nullable=True))

def downgrade():
    op.drop_table("login_throttles")
