"""D-1 업무·연락 시도와 권한. Downgrade는 합성 시험 DB에서만 실행한다."""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261014_0012"
down_revision: str | None = "20261002_0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _user(column: str, nullable: bool = False) -> sa.Column:
    return sa.Column(column, sa.Uuid(), sa.ForeignKey("iam.users.id", ondelete="RESTRICT"), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "d1_tasks",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("appointment_id", sa.Uuid(), sa.ForeignKey("appointments.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("appointment_version", sa.Integer(), nullable=False),
        sa.Column("service_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("policy", sa.String(30), nullable=False),
        sa.Column("core_fingerprint", sa.String(64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("closures", postgresql.JSONB(), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("ended_reason", sa.String(30)),
        _user("ended_by_user_id", True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("appointment_id", "service_date", name="uq_d1_task_exam_date"),
        sa.CheckConstraint("policy IN ('CALENDAR_DAY','PREVIOUS_OPERATION_DAY')", name="policy"),
        sa.CheckConstraint("due_date < service_date", name="due_before_exam"),
    )
    op.create_index("ix_d1_tasks_appointment_id", "d1_tasks", ["appointment_id"])
    op.create_index("ix_d1_tasks_due_date", "d1_tasks", ["due_date"])
    op.create_index("uq_d1_task_active", "d1_tasks", ["appointment_id"], unique=True, postgresql_where=sa.text("ended_at IS NULL"))
    op.create_table(
        "d1_attempts",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("task_id", sa.Uuid(), sa.ForeignKey("d1_tasks.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("appointment_version", sa.Integer(), nullable=False),
        sa.Column("contact", sa.String(20), nullable=False),
        sa.Column("intent", sa.String(20), nullable=False),
        sa.Column("state", sa.String(30), nullable=False),
        *[sa.Column(column, sa.Boolean(), nullable=False) for column in (
            "fasting_confirmed", "bowel_prep_confirmed", "medication_confirmed", "arrival_confirmed")],
        _user("assignee_user_id"), _user("recorded_by_user_id"),
        sa.Column("attempted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True)),
        sa.Column("recall_at", sa.DateTime(timezone=True)),
        sa.Column("medication_fingerprint", sa.String(64), nullable=False),
        sa.Column("core_fingerprint", sa.String(64), nullable=False),
        sa.Column("memo_ciphertext", sa.LargeBinary()),
        sa.UniqueConstraint("task_id", "sequence", name="uq_d1_attempt_sequence"),
        sa.CheckConstraint("contact IN ('PHONE','SMS','UNREACHABLE')", name="contact"),
        sa.CheckConstraint("intent IN ('PROCEED','CHANGE','CANCEL','UNKNOWN')", name="intent"),
        sa.CheckConstraint("state IN ('IN_PROGRESS','RECONTACT_REQUIRED','COMPLETED')", name="state"),
        sa.CheckConstraint("state = 'COMPLETED' OR recall_at IS NOT NULL", name="recall_required"),
        sa.CheckConstraint("state != 'COMPLETED' OR (contact != 'UNREACHABLE' AND intent = 'PROCEED' AND fasting_confirmed AND medication_confirmed AND arrival_confirmed)", name="completion_checks"),
    )
    op.create_index("ix_d1_attempts_task_id", "d1_attempts", ["task_id"])
    bind = op.get_bind()
    for code, description, roles in (
        ("d1.read", "D-1 확인과 연락 이력 조회", ["ADMIN", "FRONT_DESK", "ENDOSCOPY_STAFF"]),
        ("d1.write", "D-1 연락·준비 확인 기록", ["ADMIN", "FRONT_DESK"]),
    ):
        bind.execute(sa.text("INSERT INTO iam.permissions (id, code, description_ko) VALUES (gen_random_uuid(), :code, :description) ON CONFLICT (code) DO NOTHING"), {"code": code, "description": description})
        bind.execute(sa.text("INSERT INTO iam.role_permissions (role_id, permission_id) SELECT r.id, p.id FROM iam.roles r CROSS JOIN iam.permissions p WHERE r.code IN :roles AND p.code = :code AND NOT EXISTS (SELECT 1 FROM iam.role_permissions rp WHERE rp.role_id = r.id AND rp.permission_id = p.id)").bindparams(sa.bindparam("roles", expanding=True)), {"roles": roles, "code": code})


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("DELETE FROM iam.role_permissions WHERE permission_id IN (SELECT id FROM iam.permissions WHERE code IN ('d1.read','d1.write'))"))
    bind.execute(sa.text("DELETE FROM iam.permissions WHERE code IN ('d1.read','d1.write')"))
    op.drop_table("d1_attempts")
    op.drop_table("d1_tasks")
