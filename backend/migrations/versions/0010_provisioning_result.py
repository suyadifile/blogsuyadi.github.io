"""store panel account reference on completed provisioning jobs
Revision ID: 0010_provisioning_result
Revises: 0009_provisioning_jobs
"""
from alembic import op
import sqlalchemy as sa

revision = "0010_provisioning_result"
down_revision = "0009_provisioning_jobs"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("provisioning_jobs", sa.Column("external_account_id", sa.String(length=160), nullable=True))
    op.add_column("provisioning_jobs", sa.Column("provisioned_expires_at", sa.String(length=40), nullable=True))


def downgrade():
    op.drop_column("provisioning_jobs", "provisioned_expires_at")
    op.drop_column("provisioning_jobs", "external_account_id")
