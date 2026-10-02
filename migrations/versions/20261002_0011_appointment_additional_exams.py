"""예약별 초음파 추가 검사

Revision ID: 20261002_0011
Revises: 20261001_0010
Create Date: 2026-10-02

- `appointment_additional_exams`: 같은 내원일에 함께 하는 초음파 검사(복부·갑상선·심장·
  경동맥). 예약마다 같은 검사는 하나만 둔다. 내시경 점유시간·수용량과 이중확인 핵심정보에는
  들어가지 않는다.

Downgrade는 초음파 추가 검사 기록을 지우므로 운영 Database에서는 Backup 후에만 실행한다.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261002_0011"
down_revision: str | None = "20261001_0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "appointment_additional_exams"


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column(
            "id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("appointment_id", sa.Uuid(), nullable=False),
        sa.Column("exam_code", sa.String(length=30), nullable=False),
        sa.CheckConstraint(
            "exam_code IN ('ABDOMINAL_US','THYROID_US','CARDIAC_US','CAROTID_US')",
            name="exam_code",
        ),
        sa.ForeignKeyConstraint(
            ["appointment_id"],
            ["appointments.id"],
            name=f"fk_{TABLE}_appointment_id_appointments",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=f"pk_{TABLE}"),
        sa.UniqueConstraint(
            "appointment_id",
            "exam_code",
            name="uq_appointment_additional_exams_appointment_code",
        ),
    )
    op.create_index(f"ix_{TABLE}_appointment_id", TABLE, ["appointment_id"])


def downgrade() -> None:
    op.drop_index(f"ix_{TABLE}_appointment_id", table_name=TABLE)
    op.drop_table(TABLE)
