from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import Principal, require_permission, verify_csrf
from app.api.preparation_presenters import present_preparation
from app.core.exceptions import ApiError
from app.db.session import get_db
from app.schemas.common import ErrorResponse
from app.schemas.preparation import (
    PreparationStatusResponse,
    PreparationWithdrawRequest,
)
from app.services import preparations as preparation_service

router = APIRouter(
    prefix="/appointments/{appointment_id}/preparation",
    tags=["preparations"],
)
preparation_reader = require_permission("appointment.read")
# PRD PRO-002: 준비 완료는 내시경 담당·관리자가 기록한다.
preparation_writer = require_permission("procedure.write")

MUTATION_RESPONSES: dict[int | str, dict[str, object]] = {
    403: {"model": ErrorResponse},
    404: {"model": ErrorResponse},
    409: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
}


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        # 동시에 들어온 준비 완료는 부분 Unique Index가 마지막으로 막는다.
        raise ApiError(
            status_code=409,
            code="PREPARATION_ALREADY_READY",
            message="다른 사용자가 먼저 준비 완료를 기록했습니다. 최신 상태를 확인해 주세요.",
        ) from exc


@router.get("", response_model=PreparationStatusResponse)
def get_preparation(
    appointment_id: UUID,
    _: Principal = Depends(preparation_reader),
    db: Session = Depends(get_db),
) -> PreparationStatusResponse:
    return present_preparation(preparation_service.get_preparation(db, appointment_id))


@router.post(
    "/ready",
    response_model=PreparationStatusResponse,
    dependencies=[Depends(verify_csrf)],
    responses=MUTATION_RESPONSES,
)
def mark_ready(
    appointment_id: UUID,
    principal: Principal = Depends(preparation_writer),
    db: Session = Depends(get_db),
) -> PreparationStatusResponse:
    result = preparation_service.mark_ready(
        db, appointment_id=appointment_id, actor_user_id=principal.user.id
    )
    response = present_preparation(result)
    _commit(db)
    return response


@router.post(
    "/withdraw",
    response_model=PreparationStatusResponse,
    dependencies=[Depends(verify_csrf)],
    responses=MUTATION_RESPONSES,
)
def withdraw_ready(
    appointment_id: UUID,
    payload: PreparationWithdrawRequest,
    principal: Principal = Depends(preparation_writer),
    db: Session = Depends(get_db),
) -> PreparationStatusResponse:
    result = preparation_service.withdraw_ready(
        db,
        appointment_id=appointment_id,
        reason=payload.reason,
        actor_user_id=principal.user.id,
    )
    response = present_preparation(result)
    _commit(db)
    return response
