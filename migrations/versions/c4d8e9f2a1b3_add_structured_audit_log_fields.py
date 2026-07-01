"""add structured audit log fields

Revision ID: c4d8e9f2a1b3
Revises: b7c3e1d4a9f2
Create Date: 2026-07-01 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "c4d8e9f2a1b3"
down_revision = "b7c3e1d4a9f2"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("audit_logs", schema=None) as batch_op:
        batch_op.add_column(sa.Column("category", sa.String(length=30), nullable=True))
        batch_op.add_column(sa.Column("summary", sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column("details_json", sa.JSON(), nullable=True))


def downgrade():
    with op.batch_alter_table("audit_logs", schema=None) as batch_op:
        batch_op.drop_column("details_json")
        batch_op.drop_column("summary")
        batch_op.drop_column("category")
