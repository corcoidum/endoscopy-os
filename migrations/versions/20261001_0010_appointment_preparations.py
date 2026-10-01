"""검사 준비 완료 기록

Revision ID: 20261001_0010
Revises: 20260923_0009
Create Date: 2026-10-01

- `appointment_preparations`: 준비 완료 당시 Gate 결과와 핵심정보 지문을 남긴다.
  핵심정보·이중확인·복용약 기록이 바뀌면 행을 지우지 않고 무효로 돌린다.
  유효한 준비 완료는 예약마다 하나만 허용한다(부분 Unique Index).
- 준비 완료 권한은 이미 있는 `procedure.write`(관리자·내시경 담당)를 쓴다.

Downgrade는 준비 완료 기록 전체를 지우므로 운영 Database에서는 Backup 후에만 실행한다.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261001_0010"
down_revision: str | None = "20260923_0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "appointment_preparations"
INDEXED_COLUMNS = (
    "appointment_id",
    "is_valid",
    "ready_by_user_id",
    "invalidated_by_user_id",
)


def _user_fk(column: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column],
        ["iam.users.id"],
        name=f"fk_{TABLE}_{column}_users",
        ondelete="RESTRICT",
    )


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column(
            "id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("appointment_id", sa.Uuid(), nullable=False),
        sa.Column(
            "is_valid", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column("core_fingerprint", sa.String(length=64), nullable=False),
        sa.Column(
            "gate_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.Column("ready_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("ready_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("invalidated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("invalidated_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("invalidation_type", sa.String(length=30), nullable=True),
        sa.Column("invalidation_reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "invalidation_type IS NULL OR invalidation_type IN ("
            "'CORE_CHANGED','VERIFICATION_CHANGED','MEDICATION_CHANGED','WITHDRAWN')",
            name="invalidation_type",
        ),
        sa.CheckConstraint(
            "is_valid OR (invalidated_at IS NOT NULL "
            "AND invalidated_by_user_id IS NOT NULL "
            "AND invalidation_type IS NOT NULL "
            "AND invalidation_reason IS NOT NULL)",
            name="invalidation_metadata",
        ),
        sa.CheckConstraint(
            "NOT is_valid OR (invalidated_at IS NULL AND invalidation_type IS NULL)",
            name="valid_without_invalidation",
        ),
        sa.ForeignKeyConstraint(
            ["appointment_id"],
            ["appointments.id"],
            name=f"fk_{TABLE}_appointment_id_appointments",
            ondelete="RESTRICT",
        ),
        _user_fk("ready_by_user_id"),
        _user_fk("invalidated_by_user_id"),
        sa.PrimaryKeyConstraint("id", name=f"pk_{TABLE}"),
    )
    for column in INDEXED_COLUMNS:
        op.create_index(f"ix_{TABLE}_{column}", TABLE, [column])
    op.create_index(
        "uq_appointment_preparations_valid",
        TABLE,
        ["appointment_id"],
        unique=True,
        postgresql_where=sa.text("is_valid"),
    )


def downgrade() -> None:
    op.drop_index("uq_appointment_preparations_valid", table_name=TABLE)
    for column in reversed(INDEXED_COLUMNS):
        op.drop_index(f"ix_{TABLE}_{column}", table_name=TABLE)
    op.drop_table(TABLE)
