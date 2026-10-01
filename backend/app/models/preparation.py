from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.iam import IAM_SCHEMA

if TYPE_CHECKING:
    from app.models.appointment import Appointment

INVALIDATION_TYPES = (
    "CORE_CHANGED",
    "VERIFICATION_CHANGED",
    "MEDICATION_CHANGED",
    "WITHDRAWN",
)


class AppointmentPreparation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """검사 준비 완료 기록(PRD PRO-002).

    준비 완료를 선언할 때의 Gate 결과와 핵심정보 지문을 남긴다. 핵심정보·이중확인·
    약제 기록이 바뀌면 행을 지우지 않고 무효로 돌려 `준비 보류`로 보이게 한다.
    """

    __tablename__ = "appointment_preparations"
    __table_args__ = (
        CheckConstraint(
            "invalidation_type IS NULL OR invalidation_type IN ("
            + ",".join(f"'{value}'" for value in INVALIDATION_TYPES)
            + ")",
            name="invalidation_type",
        ),
        # 무효 행은 언제·누가·왜 무효로 돌렸는지 반드시 남긴다.
        CheckConstraint(
            "is_valid OR (invalidated_at IS NOT NULL "
            "AND invalidated_by_user_id IS NOT NULL "
            "AND invalidation_type IS NOT NULL "
            "AND invalidation_reason IS NOT NULL)",
            name="invalidation_metadata",
        ),
        CheckConstraint(
            "NOT is_valid OR (invalidated_at IS NULL AND invalidation_type IS NULL)",
            name="valid_without_invalidation",
        ),
        # 유효한 준비 완료는 예약마다 하나뿐이다.
        Index(
            "uq_appointment_preparations_valid",
            "appointment_id",
            unique=True,
            postgresql_where=text("is_valid"),
            sqlite_where=text("is_valid = 1"),
        ),
    )

    appointment_id: Mapped[UUID] = mapped_column(
        ForeignKey("appointments.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    is_valid: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
        index=True,
    )
    # 준비 완료 당시 핵심정보 지문. 지금 지문과 다르면 준비 완료로 보지 않는다.
    core_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    # 준비 완료 당시 Gate 항목별 상태(이중확인·약제).
    gate_snapshot: Mapped[dict[str, object]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"), nullable=False
    )
    ready_by_user_id: Mapped[UUID] = mapped_column(
        ForeignKey(f"{IAM_SCHEMA}.users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    ready_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    invalidated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    invalidated_by_user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey(f"{IAM_SCHEMA}.users.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    invalidation_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    invalidation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    appointment: Mapped[Appointment] = relationship(back_populates="preparations")
