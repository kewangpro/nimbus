"""add task_feedback and user preferences

Revision ID: b7e2c91a4f08
Revises: 917486501dbb
Create Date: 2026-11-30 11:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "b7e2c91a4f08"
down_revision: Union[str, None] = "917486501dbb"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "preferences",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql").with_variant(sa.JSON(), "sqlite"),
            nullable=True,
        ),
    )
    op.create_table(
        "task_feedback",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("issue_id", sa.UUID(), nullable=False),
        sa.Column("schedule_rating", sa.String(), nullable=False),
        sa.Column("priority_rating", sa.String(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column(
            "context",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql").with_variant(sa.JSON(), "sqlite"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True),
        sa.ForeignKeyConstraint(["issue_id"], ["issues.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "issue_id", name="uq_task_feedback_user_issue"),
    )
    op.create_index(op.f("ix_task_feedback_id"), "task_feedback", ["id"], unique=False)
    op.create_index(op.f("ix_task_feedback_issue_id"), "task_feedback", ["issue_id"], unique=False)
    op.create_index(op.f("ix_task_feedback_user_id"), "task_feedback", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_task_feedback_user_id"), table_name="task_feedback")
    op.drop_index(op.f("ix_task_feedback_issue_id"), table_name="task_feedback")
    op.drop_index(op.f("ix_task_feedback_id"), table_name="task_feedback")
    op.drop_table("task_feedback")
    op.drop_column("users", "preferences")
