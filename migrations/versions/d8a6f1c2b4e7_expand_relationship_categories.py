"""expand relationship categories

Revision ID: d8a6f1c2b4e7
Revises: c4d8e9f2a1b3
Create Date: 2026-07-03 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "d8a6f1c2b4e7"
down_revision = "c4d8e9f2a1b3"
branch_labels = None
depends_on = None


DEFAULT_RELATIONS = ["가족", "친척", "친구", "직장", "지인", "기타"]


def upgrade():
    with op.batch_alter_table("relationship_categories", schema=None) as batch_op:
        batch_op.add_column(sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()))
        batch_op.add_column(sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch_op.add_column(sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("deleted_by_name", sa.String(length=80), nullable=True))

    bind = op.get_bind()
    events = bind.execute(sa.text("SELECT id FROM events")).mappings().all()
    for event in events:
        event_id = event["id"]
        rows = bind.execute(
            sa.text(
                """
                SELECT id, name, sort_order, created_at
                FROM relationship_categories
                WHERE event_id = :event_id
                ORDER BY sort_order ASC, created_at ASC, id ASC
                """
            ),
            {"event_id": event_id},
        ).mappings().all()
        rows_by_name = {row["name"]: row for row in rows}

        for index, name in enumerate(DEFAULT_RELATIONS):
            existing = rows_by_name.get(name)
            if existing:
                bind.execute(
                    sa.text(
                        """
                        UPDATE relationship_categories
                        SET sort_order = :sort_order,
                            is_active = TRUE,
                            is_default = TRUE,
                            deleted_at = NULL,
                            deleted_by_name = NULL
                        WHERE id = :id
                        """
                    ),
                    {"sort_order": index, "id": existing["id"]},
                )
            else:
                bind.execute(
                    sa.text(
                        """
                        INSERT INTO relationship_categories
                            (event_id, name, sort_order, is_active, is_default, created_at)
                        VALUES
                            (:event_id, :name, :sort_order, TRUE, TRUE, CURRENT_TIMESTAMP)
                        """
                    ),
                    {"event_id": event_id, "name": name, "sort_order": index},
                )

        custom_rows = [row for row in rows if row["name"] not in DEFAULT_RELATIONS]
        for offset, row in enumerate(custom_rows, start=len(DEFAULT_RELATIONS)):
            bind.execute(
                sa.text(
                    """
                    UPDATE relationship_categories
                    SET sort_order = :sort_order
                    WHERE id = :id
                    """
                ),
                {"sort_order": offset, "id": row["id"]},
            )


def downgrade():
    with op.batch_alter_table("relationship_categories", schema=None) as batch_op:
        batch_op.drop_column("deleted_by_name")
        batch_op.drop_column("deleted_at")
        batch_op.drop_column("is_default")
        batch_op.drop_column("is_active")
