from datetime import date, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import Principal, require_permission, verify_csrf
from app.core.clock import today_in_seoul
from app.core.config import Settings, get_settings
from app.core.exceptions import ApiError
from app.db.session import get_db
from app.models import Appointment
from app.schemas.d1 import D1AttemptRequest, D1QueueResponse, D1StatusResponse
from app.services import d1 as service

router = APIRouter(tags=["d1"])
reader = require_permission("d1.read")
writer = require_permission("d1.write")


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(
            status_code=409,
            code="D1_STALE",
            message="다른 직원이 먼저 기록했습니다. 최신 상태를 다시 확인해 주세요.",
        ) from exc


@router.get("/d1/queue", response_model=D1QueueResponse)
def queue(
    work_date: date | None = None,
    _: Principal = Depends(reader),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> D1QueueResponse:
    day = work_date or today_in_seoul()
    items = []
    if settings.d1_policy:
        # 미완료 과거 예약도 남긴다. 미래 검사는 42일까지 조회한다.
        ids = db.scalars(
            select(Appointment.id)
            .where(
                Appointment.workflow_state == "BOOKED",
                Appointment.service_date <= day + timedelta(days=42),
            )
            .order_by(Appointment.scheduled_start_at)
        )
        for appointment_id in ids:
            item = service.status(
                db, appointment_id, settings, detail=False, work_date=day
            )
            if (
                item.due_date
                and item.due_date <= day
                and (item.state != "COMPLETED" or item.due_date == day)
            ):
                items.append(item)
    items.sort(
        key=lambda item: (
            "재연락 예정시각 경과" not in item.risk_reasons,
            item.due_date or day,
            item.appointment.service_date,
            item.appointment.start_time,
        )
    )
    return D1QueueResponse(
        work_date=day,
        policy=settings.d1_policy,
        warning=service.POLICY_WARNING if settings.d1_policy is None else None,
        items=items,
    )


@router.get("/appointments/{appointment_id}/d1", response_model=D1StatusResponse)
def get_status(
    appointment_id: UUID,
    _: Principal = Depends(reader),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> D1StatusResponse:
    return service.status(db, appointment_id, settings)


@router.post(
    "/appointments/{appointment_id}/d1/task",
    response_model=D1StatusResponse,
    dependencies=[Depends(verify_csrf)],
)
def ensure_task(
    appointment_id: UUID,
    _: Principal = Depends(writer),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> D1StatusResponse:
    service.ensure_task(db, appointment_id, settings)
    _commit(db)
    return service.status(db, appointment_id, settings)


@router.post(
    "/appointments/{appointment_id}/d1/attempts",
    response_model=D1StatusResponse,
    dependencies=[Depends(verify_csrf)],
)
def record_attempt(
    appointment_id: UUID,
    payload: D1AttemptRequest,
    principal: Principal = Depends(writer),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> D1StatusResponse:
    service.record_attempt(db, appointment_id, payload, principal.user.id, settings)
    _commit(db)
    return service.status(db, appointment_id, settings)
