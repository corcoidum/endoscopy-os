"""검사 준비 완료 Gate(PRD PRO-002, VER-004).

- 유효한 인적사항 1·2차 확인과 약제 확인 완료(중단 약은 환자 안내와 실제 중단 확인까지)
  없이 준비 완료를 기록할 수 없다. 화면이 아니라 이 Service가 Gate를 판정한다.
- 준비 완료 뒤 핵심정보·이중확인·복용약 기록이 바뀌면 기록을 무효로 돌리고
  `ON_HOLD`(준비 보류)로 보여 준다. 다시 준비 완료하려면 사람이 Gate를 통과시켜야 한다.
- 유효 기록이 남아 있어도 지금 지문이나 Gate가 맞지 않으면 준비 완료로 보지 않는다.
- PACS 확인(DEC-31)과 장정결제 등 준비 Checklist는 아직 Gate에 넣지 않는다.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import ApiError
from app.models import (
    Appointment,
    AppointmentPreparation,
    MedicationReview,
    Patient,
    User,
)
from app.services.medications import medication_state
from app.services.preparation_core import invalidate_appointment_preparation
from app.services.verification_core import (
    ACTIVE_WORKFLOW_STATE,
    core_snapshot,
    fingerprint,
    verification_state,
)

MEDICATION_READY_STATES = ("NOT_REQUIRED", "COMPLETE")

VERIFICATION_DETAILS = {
    "UNVERIFIED": "1차 확인 전",
    "PRIMARY_DONE": "2차 확인 대기",
    "REVERIFY_REQUIRED": "핵심정보가 바뀌어 다시 확인 필요",
    "VERIFIED": "1·2차 확인 완료",
}

MEDICATION_DETAILS = {
    "NOT_REQUIRED": "약제 확인 대상 아님",
    "CHECK_REQUIRED": "복용약 확인 필요",
    "PHYSICIAN_REQUIRED": "의사 결정 필요",
    "RE_REVIEW_REQUIRED": "검사일이 바뀌어 의사 재검토 필요",
    "NOTIFICATION_REQUIRED": "환자 안내 필요",
    "HOLD_CONFIRMATION_REQUIRED": "실제 중단 확인 필요",
    "COMPLETE": "약제 확인 완료",
}


@dataclass(frozen=True)
class GateCheck:
    code: str
    label: str
    satisfied: bool
    state: str
    detail: str


@dataclass(frozen=True)
class PreparationStatus:
    appointment: Appointment
    state: str
    checks: list[GateCheck]
    records: list[AppointmentPreparation]
    user_names: dict[UUID, str]


def gate_checks(appointment: Appointment) -> list[GateCheck]:
    """준비 완료 Gate 항목. 예약의 이중확인·복용약 기록이 함께 로드돼 있어야 정확하다."""

    verification = verification_state(appointment.verifications)
    medication = medication_state(appointment)
    return [
        GateCheck(
            code="VERIFICATION",
            label="인적사항 1·2차 확인",
            satisfied=verification == "VERIFIED",
            state=verification,
            detail=VERIFICATION_DETAILS[verification],
        ),
        GateCheck(
            code="MEDICATION",
            label="약제 확인",
            satisfied=medication in MEDICATION_READY_STATES,
            state=medication,
            detail=MEDICATION_DETAILS[medication],
        ),
    ]


def _latest(records: list[AppointmentPreparation]) -> AppointmentPreparation | None:
    return max(records, key=lambda item: item.ready_at, default=None)


def _derive_state(appointment: Appointment, checks: list[GateCheck]) -> str:
    records = list(appointment.preparations)
    valid = next((item for item in records if item.is_valid), None)
    if valid is not None:
        current = fingerprint(core_snapshot(appointment))
        if valid.core_fingerprint == current and all(item.satisfied for item in checks):
            return "READY"
        return "ON_HOLD"
    latest = _latest(records)
    # 직원이 스스로 준비 완료를 취소한 경우는 처음 상태로, 변경으로 풀린 경우는 보류로 본다.
    if latest is None or latest.invalidation_type == "WITHDRAWN":
        return "NOT_READY"
    return "ON_HOLD"


def preparation_state(appointment: Appointment) -> str:
    """예약 목록용 준비 상태. 이중확인·복용약·준비 기록이 함께 로드돼 있어야 한다."""

    return _derive_state(appointment, gate_checks(appointment))


def _not_found() -> ApiError:
    return ApiError(
        status_code=404,
        code="APPOINTMENT_NOT_FOUND",
        message="예약을 찾을 수 없습니다.",
    )


def _load_appointment(db: Session, appointment_id: UUID, *, lock: bool) -> Appointment:
    statement = (
        select(Appointment)
        .where(Appointment.id == appointment_id)
        .options(
            selectinload(Appointment.procedures),
            selectinload(Appointment.patient),
            selectinload(Appointment.verifications),
            selectinload(Appointment.medication_review).selectinload(
                MedicationReview.items
            ),
            selectinload(Appointment.preparations),
        )
        .execution_options(populate_existing=True)
    )
    if lock:
        appointment = db.get(Appointment, appointment_id)
        if appointment is None:
            raise _not_found()
        # 이중확인과 같은 순서(환자 → 예약)로 잠가 핵심정보 변경·확인·복용약 기록과 한 줄로 세운다.
        db.scalar(
            select(Patient)
            .where(Patient.id == appointment.patient_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        statement = statement.with_for_update()
    loaded = db.scalar(statement)
    if loaded is None:
        raise _not_found()
    return loaded


def _status(db: Session, appointment: Appointment) -> PreparationStatus:
    records = sorted(appointment.preparations, key=lambda item: item.ready_at, reverse=True)
    user_ids = {item.ready_by_user_id for item in records} | {
        item.invalidated_by_user_id for item in records if item.invalidated_by_user_id
    }
    user_names = (
        {
            user.id: user.display_name
            for user in db.scalars(select(User).where(User.id.in_(user_ids))).all()
        }
        if user_ids
        else {}
    )
    checks = gate_checks(appointment)
    return PreparationStatus(
        appointment=appointment,
        state=_derive_state(appointment, checks),
        checks=checks,
        records=records,
        user_names=user_names,
    )


def get_preparation(db: Session, appointment_id: UUID) -> PreparationStatus:
    return _status(db, _load_appointment(db, appointment_id, lock=False))


def _require_active(appointment: Appointment) -> None:
    if appointment.workflow_state != ACTIVE_WORKFLOW_STATE:
        raise ApiError(
            status_code=409,
            code="APPOINTMENT_NOT_ACTIVE",
            message="취소되었거나 No-show로 기록된 예약은 준비 완료로 기록할 수 없습니다.",
        )


def _reload(db: Session, appointment: Appointment) -> Appointment:
    db.flush()
    return _load_appointment(db, appointment.id, lock=False)


def mark_ready(
    db: Session,
    *,
    appointment_id: UUID,
    actor_user_id: UUID,
    now: datetime | None = None,
) -> PreparationStatus:
    """Gate를 다시 판정한 뒤 준비 완료를 기록한다. 하나라도 빠지면 409로 막는다."""

    now = now or datetime.now(UTC)
    appointment = _load_appointment(db, appointment_id, lock=True)
    _require_active(appointment)
    checks = gate_checks(appointment)
    state = _derive_state(appointment, checks)
    if state == "READY":
        raise ApiError(
            status_code=409,
            code="PREPARATION_ALREADY_READY",
            message="이미 준비 완료로 기록된 예약입니다. 최신 상태를 확인해 주세요.",
        )
    missing = [item for item in checks if not item.satisfied]
    if missing:
        raise ApiError(
            status_code=409,
            code="PREPARATION_INCOMPLETE",
            message="준비 완료 전에 끝내야 할 항목이 있습니다: "
            + ", ".join(f"{item.label}({item.detail})" for item in missing),
        )
    # Gate는 통과했는데 지문이 달라 보류된 유효 기록이 남아 있다면 먼저 내린다.
    invalidate_appointment_preparation(
        db,
        appointment.id,
        invalidation_type="CORE_CHANGED",
        reason="준비 완료 당시와 핵심정보가 달라 새 준비 완료로 대체",
        actor_user_id=actor_user_id,
        now=now,
    )
    db.add(
        AppointmentPreparation(
            appointment_id=appointment.id,
            is_valid=True,
            core_fingerprint=fingerprint(core_snapshot(appointment)),
            gate_snapshot={item.code: item.state for item in checks},
            ready_by_user_id=actor_user_id,
            ready_at=now,
        )
    )
    return _status(db, _reload(db, appointment))


def withdraw_ready(
    db: Session,
    *,
    appointment_id: UUID,
    reason: str,
    actor_user_id: UUID,
    now: datetime | None = None,
) -> PreparationStatus:
    """잘못 기록한 준비 완료를 사유와 함께 취소한다. 기록은 지우지 않는다."""

    appointment = _load_appointment(db, appointment_id, lock=True)
    count = invalidate_appointment_preparation(
        db,
        appointment.id,
        invalidation_type="WITHDRAWN",
        reason=reason.strip(),
        actor_user_id=actor_user_id,
        now=now,
    )
    if count == 0:
        raise ApiError(
            status_code=409,
            code="PREPARATION_NOT_READY",
            message="취소할 준비 완료 기록이 없습니다. 최신 상태를 확인해 주세요.",
        )
    return _status(db, _reload(db, appointment))
