"""검사 준비 완료 기록의 자동 무효화.

예약·환자·이중확인·복용약 Service가 모두 쓰므로 Model에만 의존한다(순환 import 방지).
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Appointment, AppointmentPreparation


def _invalidate(
    items: list[AppointmentPreparation],
    *,
    invalidation_type: str,
    reason: str,
    actor_user_id: UUID,
    now: datetime | None,
) -> int:
    moment = now or datetime.now(UTC)
    for item in items:
        item.is_valid = False
        item.invalidated_at = moment
        item.invalidated_by_user_id = actor_user_id
        item.invalidation_type = invalidation_type
        item.invalidation_reason = reason
    return len(items)


def invalidate_appointment_preparation(
    db: Session,
    appointment_id: UUID,
    *,
    invalidation_type: str,
    reason: str,
    actor_user_id: UUID,
    now: datetime | None = None,
) -> int:
    """예약의 유효한 준비 완료를 무효로 돌린다. 행은 지우지 않는다."""

    items = list(
        db.scalars(
            select(AppointmentPreparation).where(
                AppointmentPreparation.appointment_id == appointment_id,
                AppointmentPreparation.is_valid.is_(True),
            )
        ).all()
    )
    count = _invalidate(
        items,
        invalidation_type=invalidation_type,
        reason=reason,
        actor_user_id=actor_user_id,
        now=now,
    )
    db.flush()
    return count


def invalidate_patient_preparations(
    db: Session,
    patient_id: UUID,
    *,
    active_workflow_state: str,
    reason: str,
    actor_user_id: UUID,
    now: datetime | None = None,
) -> int:
    """환자 핵심정보가 바뀌면 그 환자의 활성 예약 준비 완료를 무효로 돌린다."""

    items = list(
        db.scalars(
            select(AppointmentPreparation)
            .join(Appointment, Appointment.id == AppointmentPreparation.appointment_id)
            .where(
                Appointment.patient_id == patient_id,
                Appointment.workflow_state == active_workflow_state,
                AppointmentPreparation.is_valid.is_(True),
            )
        ).all()
    )
    count = _invalidate(
        items,
        invalidation_type="CORE_CHANGED",
        reason=reason,
        actor_user_id=actor_user_id,
        now=now,
    )
    db.flush()
    return count
