from datetime import UTC, datetime
from typing import cast
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.clock import to_seoul
from app.core.config import Settings
from app.core.exceptions import ApiError
from app.models import Appointment, ProcedureExecution, User
from app.schemas.procedure_execution import (
    BowelPreparation,
    ExecutionStatus,
    ProcedureExecutionResponse,
    ProcedureOutcome,
    SaveProcedureExecution,
)
from app.services.field_crypto import (
    decode_test_ciphertext,
    decrypted,
    encrypt_text,
    uses_test_ciphertext,
)


def already_recorded() -> ApiError:
    return ApiError(
        status_code=409,
        code="PROCEDURE_ALREADY_RECORDED",
        message="이미 검사 결과가 기록되어 있습니다. 기존 기록을 확인해 주세요.",
    )


def has_execution(db: Session, appointment_id: UUID) -> bool:
    return db.scalar(
        select(ProcedureExecution.id).where(ProcedureExecution.appointment_id == appointment_id)
    ) is not None


def _not_found() -> ApiError:
    return ApiError(
        status_code=404, code="APPOINTMENT_NOT_FOUND", message="예약을 찾을 수 없습니다."
    )


def _invalid(message: str) -> ApiError:
    return ApiError(status_code=422, code="PROCEDURE_EXECUTION_INVALID", message=message)


def _with_timezone(value: datetime) -> datetime:
    # SQLite의 합성 데이터 테스트는 UTC Offset을 보존하지 않는다.
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def get_execution(
    db: Session, appointment_id: UUID, settings: Settings, *, can_view_notes: bool
) -> ProcedureExecutionResponse | None:
    if db.get(Appointment, appointment_id) is None:
        raise _not_found()

    cols = [ProcedureExecution.interruption_reason_ciphertext, ProcedureExecution.memo_ciphertext]
    test_ciphertext = uses_test_ciphertext(db)
    # 조회 전용 사용자에게는 복호화/조회 자체를 하지 않는다.
    statement = select(
        ProcedureExecution.id,
        ProcedureExecution.status,
        ProcedureExecution.upper_outcome,
        ProcedureExecution.colon_outcome,
        ProcedureExecution.started_at,
        ProcedureExecution.ended_at,
        ProcedureExecution.bowel_preparation,
        ProcedureExecution.recorded_at,
        User.display_name,
    ).join(User, User.id == ProcedureExecution.recorded_by_user_id)
    if can_view_notes:
        statement = statement.add_columns(
            *cols if test_ciphertext else [decrypted(col, settings) for col in cols]
        )
    row = db.execute(
        statement.where(ProcedureExecution.appointment_id == appointment_id)
    ).one_or_none()
    if row is None:
        return None

    reason: str | None = None
    memo: str | None = None
    if can_view_notes:
        reason_value, memo_value = row[9], row[10]
        if test_ciphertext:
            reason = decode_test_ciphertext(reason_value)
            memo = decode_test_ciphertext(memo_value)
        else:
            reason, memo = reason_value, memo_value
    return ProcedureExecutionResponse(
        id=row.id,
        status=cast(ExecutionStatus, row.status),
        upper_outcome=cast(ProcedureOutcome | None, row.upper_outcome),
        colon_outcome=cast(ProcedureOutcome | None, row.colon_outcome),
        started_at=_with_timezone(row.started_at),
        ended_at=_with_timezone(row.ended_at),
        bowel_preparation=cast(BowelPreparation | None, row.bowel_preparation),
        interruption_reason=reason,
        memo=memo,
        recorded_by_name=row.display_name,
        recorded_at=_with_timezone(row.recorded_at),
    )


def save_execution(
    db: Session,
    appointment_id: UUID,
    payload: SaveProcedureExecution,
    actor_user_id: UUID,
    settings: Settings,
) -> ProcedureExecutionResponse:
    appointment = db.scalar(
        select(Appointment)
        .where(Appointment.id == appointment_id)
        .with_for_update()
        .options(selectinload(Appointment.procedures))
        .execution_options(populate_existing=True)
    )
    if appointment is None:
        raise _not_found()
    if has_execution(db, appointment_id):
        raise already_recorded()
    if appointment.workflow_state != "BOOKED" or appointment.row_version != payload.row_version:
        raise ApiError(
            status_code=409,
            code="PROCEDURE_APPOINTMENT_CHANGED",
            message="예약 상태나 일정이 바뀌었습니다. 닫고 최신 예약을 다시 열어 주세요.",
        )

    now = datetime.now(UTC)
    started_at = payload.started_at.astimezone(UTC)
    ended_at = payload.ended_at.astimezone(UTC)
    if ended_at <= started_at:
        raise _invalid("종료 시각은 시작 시각보다 늦어야 합니다.")
    if to_seoul(started_at).date() != appointment.service_date or ended_at > now:
        raise _invalid("예약일의 실제 시작 시각과 현재까지의 종료 시각을 입력해 주세요.")

    planned = {procedure.procedure_code for procedure in appointment.procedures}
    outcomes = {
        code: value
        for code, value in (("UPPER", payload.upper_outcome), ("COLON", payload.colon_outcome))
        if value is not None
    }
    if not planned or set(outcomes) != planned:
        raise _invalid("예약된 위·대장 검사마다 실제 시행 결과를 선택해 주세요.")
    values = list(outcomes.values())
    if all(value == "NOT_PERFORMED" for value in values):
        raise _invalid("시행한 검사가 없으면 실제 검사 결과로 기록할 수 없습니다.")
    reason = payload.interruption_reason or None
    if "ABORTED" in values and reason is None:
        raise _invalid("중단한 검사가 있으면 사유를 입력해 주세요.")
    if "ABORTED" not in values and reason is not None:
        raise _invalid("중단한 검사에만 중단 사유를 입력할 수 있습니다.")
    if payload.bowel_preparation and outcomes.get("COLON") not in ("COMPLETED", "ABORTED"):
        raise _invalid("실제로 시작한 대장내시경에만 장정결 평가를 기록할 수 있습니다.")
    status = (
        "COMPLETED" if all(value == "COMPLETED" for value in values)
        else "PARTIAL" if "COMPLETED" in values
        else "ABORTED"
    )
    record = ProcedureExecution(
        appointment_id=appointment_id,
        status=status,
        upper_outcome=payload.upper_outcome,
        colon_outcome=payload.colon_outcome,
        started_at=started_at,
        ended_at=ended_at,
        bowel_preparation=payload.bowel_preparation,
        interruption_reason_ciphertext=encrypt_text(db, reason, settings),
        memo_ciphertext=encrypt_text(db, payload.memo or None, settings),
        recorded_at=now,
        recorded_by_user_id=actor_user_id,
    )
    db.add(record)
    db.flush()
    result = get_execution(db, appointment_id, settings, can_view_notes=True)
    assert result is not None
    return result
