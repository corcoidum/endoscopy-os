"""Store finalized endoscopy execution separately from the appointment plan."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261202_0013"
down_revision: str | None = "20261014_0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "procedure_executions"
OUTCOMES = "('COMPLETED','ABORTED','NOT_PERFORMED')"


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("appointment_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("upper_outcome", sa.String(20)),
        sa.Column("colon_outcome", sa.String(20)),
        sa.Column("bowel_preparation", sa.String(20)),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("interruption_reason_ciphertext", sa.LargeBinary()),
        sa.Column("memo_ciphertext", sa.LargeBinary()),
        sa.Column("recorded_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('COMPLETED','PARTIAL','ABORTED')", name="status"),
        sa.CheckConstraint(f"upper_outcome IN {OUTCOMES}", name="upper_outcome"),
        sa.CheckConstraint(f"colon_outcome IN {OUTCOMES}", name="colon_outcome"),
        sa.CheckConstraint(
            "bowel_preparation IN ('ADEQUATE','INADEQUATE','NOT_ASSESSED')",
            name="bowel_preparation",
        ),
        sa.CheckConstraint("ended_at > started_at", name="chronology"),
        sa.ForeignKeyConstraint(
            ["appointment_id"], ["appointments.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["recorded_by_user_id"], ["iam.users.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("appointment_id", name="uq_procedure_executions_appointment_id"),
    )


def downgrade() -> None:
    # 결과 기록이 지워지므로 운영 DB에서는 검토 없이 다운그레이드하지 않는다.
    op.drop_table(TABLE)
