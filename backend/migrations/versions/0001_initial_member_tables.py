"""Create member, session and one-time token tables."""
from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("members",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email_normalized", sa.String(320), nullable=False),
        sa.Column("display_name", sa.String(120), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("email_normalized", name="uq_members_email_normalized"))
    op.create_index("ix_members_email_normalized", "members", ["email_normalized"])
    op.create_index("ix_members_status", "members", ["status"])
    op.create_table("member_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("member_id", sa.String(36), sa.ForeignKey("members.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("user_agent_digest", sa.String(64), nullable=True),
        sa.UniqueConstraint("token_hash", name="uq_member_sessions_token_hash"))
    op.create_index("ix_member_sessions_member_id", "member_sessions", ["member_id"])
    op.create_index("ix_member_sessions_token_hash", "member_sessions", ["token_hash"])
    op.create_index("ix_member_sessions_expires_at", "member_sessions", ["expires_at"])
    op.create_table("member_tokens",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("member_id", sa.String(36), sa.ForeignKey("members.id", ondelete="CASCADE"), nullable=False),
        sa.Column("purpose", sa.String(32), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("token_hash", name="uq_member_tokens_token_hash"))
    op.create_index("ix_member_tokens_member_id", "member_tokens", ["member_id"])
    op.create_index("ix_member_tokens_purpose", "member_tokens", ["purpose"])
    op.create_index("ix_member_tokens_token_hash", "member_tokens", ["token_hash"])
    op.create_index("ix_member_tokens_expires_at", "member_tokens", ["expires_at"])
    op.create_index("ix_member_tokens_purpose_expiry", "member_tokens", ["purpose", "expires_at"])

def downgrade():
    op.drop_table("member_tokens")
    op.drop_table("member_sessions")
    op.drop_table("members")
