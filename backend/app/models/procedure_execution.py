from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    LargeBinary,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDPrimaryKeyMixin
from app.models.iam import IAM_SCHEMA

STATES = "('COMPLETED','PARTIAL','ABORTED')"
OUTCOMES = "('COMPLETED','ABORTED','NOT_PERFORMED')"
BOWEL = "('ADEQUATE','INADEQUATE','NOT_ASSESSED')"


class ProcedureExecution(UUIDPrimaryKeyMixin, Base):
    """Finalized outcome, independent of the scheduled appointment."""

    __tablename__ = "procedure_executions"
    __table_args__ = (
        UniqueConstraint("appointment_id", name="uq_procedure_executions_appointment_id"),
        CheckConstraint(f"status IN {STATES}", name="status"),
        CheckConstraint(f"upper_outcome IN {OUTCOMES}", name="upper_outcome"),
        CheckConstraint(f"colon_outcome IN {OUTCOMES}", name="colon_outcome"),
        CheckConstraint(f"bowel_preparation IN {BOWEL}", name="bowel_preparation"),
        CheckConstraint("ended_at > started_at", name="chronology"),
    )

    appointment_id: Mapped[UUID] = mapped_column(
        ForeignKey("appointments.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    upper_outcome: Mapped[str | None] = mapped_column(String(20))
    colon_outcome: Mapped[str | None] = mapped_column(String(20))
    bowel_preparation: Mapped[str | None] = mapped_column(String(20))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    interruption_reason_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    memo_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    recorded_by_user_id: Mapped[UUID] = mapped_column(
        ForeignKey(f"{IAM_SCHEMA}.users.id", ondelete="RESTRICT"), nullable=False
    )
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
