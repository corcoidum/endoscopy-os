from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import D1Task


def end_tasks(
    db: Session,
    appointment_id: UUID,
    reason: str,
    actor_user_id: UUID,
    now: datetime | None = None,
) -> None:
    """예약 변경·취소와 같은 Transaction에서 이전 D-1 업무를 종료한다."""
    for task in db.scalars(
        select(D1Task).where(
            D1Task.appointment_id == appointment_id, D1Task.ended_at.is_(None)
        )
    ):
        task.ended_at = now or datetime.now(UTC)
        task.ended_reason = reason
        task.ended_by_user_id = actor_user_id
        task.closures = [
            *task.closures,
            {
                "appointment_version": task.appointment_version,
                "ended_at": task.ended_at.isoformat(),
                "reason": reason,
                "actor_user_id": str(actor_user_id),
            },
        ]
