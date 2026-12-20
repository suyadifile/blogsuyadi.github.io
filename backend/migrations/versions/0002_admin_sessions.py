"""Add admin authentication session storage."""
from alembic import op
import sqlalchemy as sa

revision = "0002_admin_sessions"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("admin_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("token_hash", name="uq_admin_sessions_token_hash"))
    op.create_index("ix_admin_sessions_token_hash", "admin_sessions", ["token_hash"])
    op.create_index("ix_admin_sessions_expires_at", "admin_sessions", ["expires_at"])

def downgrade():
    op.drop_table("admin_sessions")
