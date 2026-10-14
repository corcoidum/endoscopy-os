"""D-1 수기 확인. 예약·준비 Gate·약제 결정을 변경하지 않는다."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.appointment_presenters import present_appointment
from app.core.clock import today_in_seoul
from app.core.config import Settings
from app.core.exceptions import ApiError
from app.models import (
    Appointment,
    D1Attempt,
    D1Task,
    Role,
    RolePermission,
    User,
    UserRole,
)
from app.schemas.d1 import (
    D1AssigneeResponse,
    D1AttemptRequest,
    D1AttemptResponse,
    D1State,
    D1StatusResponse,
    D1TaskResponse,
)
from app.services.appointments import resolve_day_policy
from app.services.auth import as_utc
from app.services.field_crypto import (
    decode_test_ciphertext,
    decrypted,
    encrypt_text,
    uses_test_ciphertext,
)
from app.services.medications import medication_state
from app.services.preparations import _load_appointment
from app.services.verification_core import core_snapshot, fingerprint

POLICY_WARNING = "D-1 산정정책 미설정(DEC-02). 운영 준비 오류: 대상일을 정하거나 업무를 생성하지 않습니다."


def due_date(db: Session, service_date: date, policy: str) -> date:
    candidate = service_date - timedelta(days=1)
    if policy == "CALENDAR_DAY":
        return candidate
    if policy != "PREVIOUS_OPERATION_DAY":
        raise ApiError(status_code=409, code="D1_POLICY_UNSET", message=POLICY_WARNING)
    # 휴진은 승인된 일정 예외와 기존 운영규칙으로만 판정한다.
    for _ in range(366):
        if not resolve_day_policy(db, candidate).closed:
            return candidate
        candidate -= timedelta(days=1)
    raise ApiError(
        status_code=409,
        code="D1_OPERATION_DAY_NOT_FOUND",
        message="직전 운영일을 찾지 못했습니다. 일정 정책을 확인해 주세요.",
    )


def medication_fingerprint(appointment: Appointment) -> str:
    review = appointment.medication_review
    return fingerprint(
        {
            "state": medication_state(appointment),
            "review_version": review.row_version if review else None,
            "items": sorted(
                str(item.id) for item in review.items if item.status == "ACTIVE"
            )
            if review
            else [],
        }
    )


def write_fingerprint(appointment: Appointment) -> str:
    return fingerprint(
        {
            "core": core_snapshot(appointment),
            "medication": medication_fingerprint(appointment),
        }
    )


def assignees(db: Session) -> list[D1AssigneeResponse]:
    statement = (
        select(User)
        .join(UserRole)
        .join(Role)
        .join(RolePermission)
        .where(User.is_active.is_(True), Role.is_active.is_(True))
        .join(RolePermission.permission)
        .where(RolePermission.permission.has(code="d1.write"))
    )
    return [
        D1AssigneeResponse(id=user.id, name=user.display_name)
        for user in db.scalars(statement).unique()
    ]


def _records(db: Session, appointment_id: UUID) -> list[D1Task]:
    return list(
        db.scalars(
            select(D1Task)
            .where(D1Task.appointment_id == appointment_id)
            .order_by(D1Task.created_at.desc(), D1Task.id)
        )
    )


def _attempts(db: Session, task: D1Task) -> list[D1Attempt]:
    return list(
        db.scalars(
            select(D1Attempt)
            .where(D1Attempt.task_id == task.id)
            .order_by(D1Attempt.sequence.desc())
        )
    )


def _name(db: Session, user_id: UUID | None) -> str | None:
    user = db.get(User, user_id) if user_id else None
    return user.display_name if user else None


def _present_task(
    db: Session,
    task: D1Task,
    settings: Settings,
    include_attempts: bool,
    current_fingerprint: str,
) -> D1TaskResponse:
    attempts = _attempts(db, task)
    if not include_attempts:
        attempts = attempts[:1]
    response_attempts = []
    for item in attempts:
        memo = (
            decode_test_ciphertext(item.memo_ciphertext)
            if uses_test_ciphertext(db)
            else db.scalar(
                select(decrypted(D1Attempt.memo_ciphertext, settings)).where(
                    D1Attempt.id == item.id
                )
            )
        )
        response_attempts.append(
            D1AttemptResponse(
                id=item.id,
                sequence=item.sequence,
                appointment_version=item.appointment_version,
                contact=item.contact,
                intent=item.intent,
                state=item.state,
                fasting_confirmed=item.fasting_confirmed,
                bowel_prep_confirmed=item.bowel_prep_confirmed,
                medication_confirmed=item.medication_confirmed,
                arrival_confirmed=item.arrival_confirmed,
                assignee_user_id=item.assignee_user_id,
                assignee_name=_name(db, item.assignee_user_id) or "",
                recorded_by_name=_name(db, item.recorded_by_user_id) or "",
                attempted_at=as_utc(item.attempted_at),
                recorded_at=as_utc(item.recorded_at),
                confirmed_at=as_utc(item.confirmed_at) if item.confirmed_at else None,
                recall_at=as_utc(item.recall_at) if item.recall_at else None,
                memo=memo,
            )
        )
    return D1TaskResponse(
        id=task.id,
        service_date=task.service_date,
        due_date=task.due_date,
        policy=task.policy,
        appointment_version=task.appointment_version,
        version=task.version,
        write_fingerprint=current_fingerprint,
        closures=task.closures,
        ended_at=as_utc(task.ended_at) if task.ended_at else None,
        ended_reason=task.ended_reason,
        ended_by_name=_name(db, task.ended_by_user_id),
        attempts=response_attempts,
    )


def status(
    db: Session,
    appointment_id: UUID,
    settings: Settings,
    *,
    now: datetime | None = None,
    detail: bool = True,
    work_date: date | None = None,
) -> D1StatusResponse:
    appointment = _load_appointment(db, appointment_id, lock=False)
    tasks = _records(db, appointment_id)
    current = next((task for task in tasks if task.ended_at is None), None)
    calculated = (
        current.due_date
        if current
        else (
            due_date(db, appointment.service_date, settings.d1_policy)
            if settings.d1_policy
            else None
        )
    )
    today = work_date or today_in_seoul(now)
    state: D1State = "PENDING"
    attempts = _attempts(db, current) if current else []
    latest = attempts[0] if attempts else None
    if appointment.workflow_state != "BOOKED":
        state = "ENDED"
    elif settings.d1_policy is None:
        state = "POLICY_UNSET"
    elif latest and current:
        state = latest.state  # type: ignore[assignment]
        if (
            latest.appointment_version != current.appointment_version
            or latest.core_fingerprint != fingerprint(core_snapshot(appointment))
            or (
                latest.state == "COMPLETED"
                and latest.medication_fingerprint != medication_fingerprint(appointment)
            )
        ):
            state = "RE_REVIEW_REQUIRED"
    elif current and current.core_fingerprint != fingerprint(
        core_snapshot(appointment)
    ):
        state = "RE_REVIEW_REQUIRED"
    elif calculated is not None and calculated > today:
        state = "NOT_DUE"
    reasons = []
    if state not in ("COMPLETED", "ENDED", "NOT_DUE", "POLICY_UNSET"):
        reasons.append("D-1 미완료")
        if latest and latest.contact == "UNREACHABLE":
            reasons.append("연락 불가")
        if latest and latest.intent in ("CHANGE", "CANCEL"):
            reasons.append(
                "예약 변경 요청" if latest.intent == "CHANGE" else "예약 취소 요청"
            )
        if (
            medication_state(appointment) not in ("COMPLETE", "NOT_REQUIRED")
            or state == "RE_REVIEW_REQUIRED"
        ):
            reasons.append(
                "약제·핵심정보 재확인 필요"
                if state == "RE_REVIEW_REQUIRED"
                else "약제 확인 미완료"
            )
        if (
            latest
            and latest.recall_at
            and as_utc(latest.recall_at) <= (now or datetime.now(UTC))
        ):
            reasons.append("재연락 예정시각 경과")
        if not latest or not latest.fasting_confirmed:
            reasons.append("금식 미확인")
        if (
            any(p.procedure_code == "COLON" for p in appointment.procedures)
            and (not latest or not latest.bowel_prep_confirmed)
        ):
            reasons.append("장정결 미확인")
        if not latest or not latest.medication_confirmed:
            reasons.append("약제 안내·복용 미확인")
        if not latest or not latest.arrival_confirmed:
            reasons.append("내원시간 미확인")
    return D1StatusResponse(
        appointment=present_appointment(appointment),
        policy=settings.d1_policy,
        warning=POLICY_WARNING if settings.d1_policy is None else None,
        due_date=calculated,
        calendar_day_before=appointment.service_date - timedelta(days=1),
        state=state,
        risk_reasons=reasons,
        current=_present_task(
            db, current, settings, detail, write_fingerprint(appointment)
        )
        if current
        else None,
        history=[
            _present_task(db, task, settings, True, write_fingerprint(appointment))
            for task in tasks
        ]
        if detail
        else [],
        assignees=assignees(db) if detail else [],
    )


def ensure_task(db: Session, appointment_id: UUID, settings: Settings) -> None:
    if settings.d1_policy is None:
        raise ApiError(status_code=409, code="D1_POLICY_UNSET", message=POLICY_WARNING)
    appointment = _load_appointment(db, appointment_id, lock=True)
    if appointment.workflow_state != "BOOKED":
        raise ApiError(
            status_code=409,
            code="APPOINTMENT_NOT_ACTIVE",
            message="활성 예약만 D-1 대상입니다.",
        )
    if any(task.ended_at is None for task in _records(db, appointment_id)):
        return
    existing = next(
        (
            task
            for task in _records(db, appointment_id)
            if task.service_date == appointment.service_date
        ),
        None,
    )
    if existing:
        # 같은 검사일로 되돌아온 예약도 논리 업무는 하나다. 종료·시도 이력은 남긴다.
        existing.appointment_version = appointment.row_version
        existing.core_fingerprint = fingerprint(core_snapshot(appointment))
        existing.version += 1
        existing.ended_at = None
        existing.ended_reason = None
        existing.ended_by_user_id = None
        db.flush()
        return
    db.add(
        D1Task(
            appointment_id=appointment_id,
            appointment_version=appointment.row_version,
            service_date=appointment.service_date,
            due_date=due_date(db, appointment.service_date, settings.d1_policy),
            policy=settings.d1_policy,
            core_fingerprint=fingerprint(core_snapshot(appointment)),
        )
    )
    db.flush()


def record_attempt(
    db: Session,
    appointment_id: UUID,
    payload: D1AttemptRequest,
    actor_user_id: UUID,
    settings: Settings,
    *,
    now: datetime | None = None,
) -> None:
    moment = now or datetime.now(UTC)
    appointment = _load_appointment(db, appointment_id, lock=True)
    task = db.get(D1Task, payload.task_id)
    if settings.d1_policy is None:
        raise ApiError(status_code=409, code="D1_POLICY_UNSET", message=POLICY_WARNING)
    if appointment.workflow_state != "BOOKED":
        raise ApiError(
            status_code=409,
            code="APPOINTMENT_NOT_ACTIVE",
            message="취소·No-show 예약은 새 D-1 확인을 받지 않습니다.",
        )
    if (
        task is None
        or task.appointment_id != appointment_id
        or task.ended_at is not None
        or task.version != payload.version
        or payload.expected_fingerprint != write_fingerprint(appointment)
    ):
        raise ApiError(
            status_code=409,
            code="D1_STALE",
            message="다른 직원이 기록했거나 예약이 바뀌었습니다. 최신 D-1 상태를 다시 확인해 주세요.",
        )
    if payload.attempted_at > moment:
        raise ApiError(
            status_code=422,
            code="D1_TIME_INVALID",
            message="연락 시도시각은 미래로 기록할 수 없습니다.",
        )
    if payload.assignee_user_id not in {user.id for user in assignees(db)}:
        raise ApiError(
            status_code=422,
            code="D1_ASSIGNEE_INVALID",
            message="활성 D-1 담당자를 선택해 주세요.",
        )
    complete = payload.state == "COMPLETED"
    colon = any(p.procedure_code == "COLON" for p in appointment.procedures)
    if complete and not (
        payload.contact != "UNREACHABLE"
        and payload.intent == "PROCEED"
        and payload.fasting_confirmed
        and payload.medication_confirmed
        and payload.arrival_confirmed
        and (not colon or payload.bowel_prep_confirmed)
        and medication_state(appointment) in ("COMPLETE", "NOT_REQUIRED")
    ):
        raise ApiError(
            status_code=422,
            code="D1_CHECKLIST_INCOMPLETE",
            message="진행 확인·금식·장정결(대장)·약제·내원시간과 현재 약제 확인을 마쳐야 D-1 완료할 수 있습니다.",
        )
    if not complete and (payload.recall_at is None or payload.recall_at <= moment):
        raise ApiError(
            status_code=422,
            code="D1_RECONTACT_REQUIRED",
            message="미완료 기록에는 담당자와 미래 재연락 예정시각이 필요합니다.",
        )
    if payload.contact == "UNREACHABLE" and payload.state != "RECONTACT_REQUIRED":
        raise ApiError(
            status_code=422,
            code="D1_RECONTACT_REQUIRED",
            message="연락 불가는 재연락 필요로 기록해 주세요.",
        )
    task.version += 1
    db.add(
        D1Attempt(
            task_id=task.id,
            sequence=task.version,
            appointment_version=task.appointment_version,
            contact=payload.contact,
            intent=payload.intent,
            state=payload.state,
            fasting_confirmed=payload.fasting_confirmed,
            bowel_prep_confirmed=payload.bowel_prep_confirmed,
            medication_confirmed=payload.medication_confirmed,
            arrival_confirmed=payload.arrival_confirmed,
            assignee_user_id=payload.assignee_user_id,
            recorded_by_user_id=actor_user_id,
            attempted_at=payload.attempted_at.astimezone(UTC),
            recorded_at=moment,
            confirmed_at=moment if complete else None,
            recall_at=None if complete else payload.recall_at,
            core_fingerprint=fingerprint(core_snapshot(appointment)),
            medication_fingerprint=medication_fingerprint(appointment),
            memo_ciphertext=encrypt_text(db, payload.memo.strip() or None, settings),
        )
    )
    db.flush()
