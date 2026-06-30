"""add event side order

Revision ID: b7c3e1d4a9f2
Revises: 263b572214d4
Create Date: 2026-06-30 19:25:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "b7c3e1d4a9f2"
down_revision = "263b572214d4"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("events", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "side_order",
                sa.String(length=20),
                nullable=False,
                server_default="bride_first",
            )
        )

    op.execute(
        """
        UPDATE events
        SET side_order = 'groom_first',
            side_a_label = '신부측',
            side_b_label = '신랑측'
        WHERE side_a_label = '신랑측'
          AND side_b_label = '신부측'
        """
    )


def downgrade():
    with op.batch_alter_table("events", schema=None) as batch_op:
        batch_op.drop_column("side_order")
