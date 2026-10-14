from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class D1Task(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "d1_tasks"
    __table_args__ = (
        UniqueConstraint("appointment_id", "service_date", name="uq_d1_task_exam_date"),
        Index(
            "uq_d1_task_active",
            "appointment_id",
            unique=True,
            postgresql_where=text("ended_at IS NULL"),
            sqlite_where=text("ended_at IS NULL"),
        ),
        CheckConstraint(
            "policy IN ('CALENDAR_DAY','PREVIOUS_OPERATION_DAY')", name="policy"
        ),
        CheckConstraint("due_date < service_date", name="due_before_exam"),
    )
    appointment_id: Mapped[UUID] = mapped_column(
        ForeignKey("appointments.id", ondelete="RESTRICT"), index=True
    )
    appointment_version: Mapped[int] = mapped_column(Integer)
    service_date: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date] = mapped_column(Date, index=True)
    policy: Mapped[str] = mapped_column(String(30))
    core_fingerprint: Mapped[str] = mapped_column(String(64))
    version: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    closures: Mapped[list[dict[str, str | int]]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"), default=list
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_reason: Mapped[str | None] = mapped_column(String(30))
    ended_by_user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("iam.users.id", ondelete="RESTRICT")
    )


class D1Attempt(UUIDPrimaryKeyMixin, Base):
    """연락·확인 시도마다 추기하고 이전 기록은 덮어쓰지 않는다."""

    __tablename__ = "d1_attempts"
    __table_args__ = (
        UniqueConstraint("task_id", "sequence", name="uq_d1_attempt_sequence"),
        CheckConstraint("contact IN ('PHONE','SMS','UNREACHABLE')", name="contact"),
        CheckConstraint(
            "intent IN ('PROCEED','CHANGE','CANCEL','UNKNOWN')", name="intent"
        ),
        CheckConstraint(
            "state IN ('IN_PROGRESS','RECONTACT_REQUIRED','COMPLETED')", name="state"
        ),
        CheckConstraint(
            "state = 'COMPLETED' OR recall_at IS NOT NULL", name="recall_required"
        ),
        CheckConstraint(
            "state != 'COMPLETED' OR (contact != 'UNREACHABLE' AND intent = 'PROCEED' AND fasting_confirmed AND medication_confirmed AND arrival_confirmed)",
            name="completion_checks",
        ),
    )
    task_id: Mapped[UUID] = mapped_column(
        ForeignKey("d1_tasks.id", ondelete="RESTRICT"), index=True
    )
    sequence: Mapped[int] = mapped_column(Integer)
    appointment_version: Mapped[int] = mapped_column(Integer)
    contact: Mapped[str] = mapped_column(String(20))
    intent: Mapped[str] = mapped_column(String(20))
    state: Mapped[str] = mapped_column(String(30))
    fasting_confirmed: Mapped[bool] = mapped_column(Boolean)
    bowel_prep_confirmed: Mapped[bool] = mapped_column(Boolean)
    medication_confirmed: Mapped[bool] = mapped_column(Boolean)
    arrival_confirmed: Mapped[bool] = mapped_column(Boolean)
    assignee_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("iam.users.id", ondelete="RESTRICT")
    )
    recorded_by_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("iam.users.id", ondelete="RESTRICT")
    )
    attempted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recall_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    medication_fingerprint: Mapped[str] = mapped_column(String(64))
    core_fingerprint: Mapped[str] = mapped_column(String(64))
    memo_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
