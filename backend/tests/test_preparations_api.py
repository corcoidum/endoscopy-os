"""검사 준비 완료 Gate API Test(PRD PRO-002, VER-004). 합성 계정·환자·약만 사용한다."""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.cli.seed_identity import ROLE_DEFINITIONS
from app.core.clock import today_in_seoul
from app.core.config import Settings
from app.core.security import hash_password
from app.db.session import get_db
from app.main import create_app
from app.models import (
    AppointmentPreparation,
    Permission,
    Role,
    RolePermission,
    StaffProfile,
    User,
    UserRole,
)
from tests.conftest import (
    ADMIN_PASSWORD,
    BOOKING_DAY,
    TEST_ORIGIN,
    SeededIdentity,
    iso,
)

ENDO_LOGIN = "endo.prep"
DESK_LOGIN = "desk.prep"
VIEWER_LOGIN = "viewer.prep"
STAFF_PASSWORD = "Synthetic-Staff-Password-42!"
UPPER = [{"procedure_code": "UPPER", "sedation_mode": "SEDATED"}]
COLON = [{"procedure_code": "COLON", "sedation_mode": "SEDATED"}]


@dataclass
class Staff:
    admin: TestClient
    admin_csrf: str
    endo: TestClient
    endo_csrf: str
    desk: TestClient
    desk_csrf: str
    viewer: TestClient
    doctor_id: UUID


def _permission(db: Session, code: str) -> Permission:
    permission = db.scalar(select(Permission).where(Permission.code == code))
    if permission is None:
        permission = Permission(code=code, description_ko=code)
        db.add(permission)
        db.flush()
    return permission


def _grant(db: Session, role: Role, codes: list[str]) -> None:
    assigned = {assignment.permission.code for assignment in role.permission_assignments}
    for code in codes:
        if code not in assigned:
            role.permission_assignments.append(RolePermission(permission=_permission(db, code)))


def _user(db: Session, login_id: str, name: str, role: Role) -> None:
    user = User(
        login_id_normalized=login_id,
        password_hash=hash_password(STAFF_PASSWORD),
        display_name=name,
        is_active=True,
        must_change_password=False,
    )
    user.role_assignments = [UserRole(role=role)]
    db.add(user)


@pytest.fixture
def app(
    session_factory: sessionmaker[Session],
    seeded_identity: SeededIdentity,
    test_settings: Settings,
) -> FastAPI:
    application = create_app(test_settings)

    def override_get_db() -> Generator[Session]:
        with session_factory() as db:
            try:
                yield db
            except Exception:
                db.rollback()
                raise

    application.dependency_overrides[get_db] = override_get_db
    return application


def _login(app: FastAPI, login_id: str, password: str) -> tuple[TestClient, str]:
    client = TestClient(app, base_url="https://testserver")
    response = client.post(
        "/api/auth/login",
        headers={"Origin": TEST_ORIGIN},
        json={"login_id": login_id, "password": password},
    )
    assert response.status_code == 200, response.text
    return client, str(response.json()["csrf_token"])


@pytest.fixture
def staff(
    app: FastAPI,
    session_factory: sessionmaker[Session],
    seeded_identity: SeededIdentity,
) -> Staff:
    """관리자(전부), 내시경 담당(2차 확인·준비 완료), 원무(준비 완료 권한 없음), 조회 전용."""

    with session_factory() as db:
        admin_role = db.get(Role, seeded_identity.role_id)
        assert admin_role is not None
        _grant(
            db,
            admin_role,
            [
                "appointment.update",
                "appointment.cancel",
                "patient.update",
                "verification.primary",
                "verification.secondary",
                "medication.read",
                "medication.write",
                "medication.decision",
                "procedure.write",
            ],
        )
        endo_role = Role(code="ENDOSCOPY_STAFF", name_ko="내시경 담당자", is_active=True)
        desk_role = Role(code="DESK_PREP", name_ko="원무 Test", is_active=True)
        viewer_role = Role(code="READ_ONLY", name_ko="조회 전용", is_active=True)
        db.add_all([endo_role, desk_role, viewer_role])
        db.flush()
        _grant(
            db,
            endo_role,
            ["appointment.read", "patient.read", "verification.secondary", "procedure.write"],
        )
        _grant(db, desk_role, ["appointment.read", "patient.read", "verification.primary"])
        _grant(db, viewer_role, ["appointment.read", "patient.read"])
        _user(db, ENDO_LOGIN, "합성 내시경 담당", endo_role)
        _user(db, DESK_LOGIN, "합성 원무 담당", desk_role)
        _user(db, VIEWER_LOGIN, "합성 조회 담당", viewer_role)
        doctor = StaffProfile(display_name="합성 원장", staff_type="DOCTOR", is_active=True)
        db.add(doctor)
        db.commit()
        doctor_id = doctor.id
    admin, admin_csrf = _login(app, "admin.test", ADMIN_PASSWORD)
    endo, endo_csrf = _login(app, ENDO_LOGIN, STAFF_PASSWORD)
    desk, desk_csrf = _login(app, DESK_LOGIN, STAFF_PASSWORD)
    viewer, _ = _login(app, VIEWER_LOGIN, STAFF_PASSWORD)
    return Staff(
        admin=admin,
        admin_csrf=admin_csrf,
        endo=endo,
        endo_csrf=endo_csrf,
        desk=desk,
        desk_csrf=desk_csrf,
        viewer=viewer,
        doctor_id=doctor_id,
    )


def _headers(csrf_token: str) -> dict[str, str]:
    return {"Origin": TEST_ORIGIN, "X-CSRF-Token": csrf_token}


def _book(
    staff: Staff,
    *,
    procedures: list[dict[str, str]] = UPPER,
    chart: str = "SYN-PREP-001",
    start_time: str = "09:00",
) -> dict[str, object]:
    patient = staff.admin.post(
        "/api/patients",
        headers=_headers(staff.admin_csrf),
        json={
            "chart_number": chart,
            "name": "합성준비환자",
            "birth_date": "1975-03-03",
            "sex": "FEMALE",
        },
    )
    assert patient.status_code == 201, patient.text
    response = staff.admin.post(
        "/api/appointments",
        headers=_headers(staff.admin_csrf),
        json={
            "patient_id": patient.json()["patient"]["id"],
            "service_date": iso(BOOKING_DAY),
            "start_time": start_time,
            "care_type": "GENERAL",
            "procedures": procedures,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _url(appointment: dict[str, object], suffix: str = "") -> str:
    return f"/api/appointments/{appointment['id']}/preparation{suffix}"


def _preparation(client: TestClient, appointment: dict[str, object]) -> dict[str, object]:
    response = client.get(_url(appointment))
    assert response.status_code == 200, response.text
    return response.json()


def _ready(staff: Staff, appointment: dict[str, object]):
    return staff.endo.post(_url(appointment, "/ready"), headers=_headers(staff.endo_csrf))


def _appointment(staff: Staff, appointment: dict[str, object]) -> dict[str, object]:
    response = staff.admin.get(f"/api/appointments/{appointment['id']}")
    assert response.status_code == 200, response.text
    return response.json()


def _verify(staff: Staff, appointment: dict[str, object]) -> None:
    """관리자 1차 → 내시경 담당 2차로 이중확인을 끝낸다."""

    base = f"/api/appointments/{appointment['id']}/verifications"
    fingerprint = staff.admin.get(base).json()["fingerprint"]
    for client, csrf, stage in (
        (staff.admin, staff.admin_csrf, "primary"),
        (staff.endo, staff.endo_csrf, "secondary"),
    ):
        response = client.post(
            f"{base}/{stage}",
            headers=_headers(csrf),
            json={"expected_fingerprint": fingerprint, "method": "IN_PERSON"},
        )
        assert response.status_code == 201, response.text


def _medication(staff: Staff, appointment: dict[str, object], suffix: str, body: object):
    return staff.admin.request(
        "PUT" if suffix == "/checklist" else "POST",
        f"/api/appointments/{appointment['id']}/medication-review{suffix}",
        headers=_headers(staff.admin_csrf),
        json=body,
    )


def _held_medication(staff: Staff, appointment: dict[str, object]) -> dict[str, object]:
    """복용약 목록 확인 → 의사 중단 결정 → 환자 안내까지 기록한 약을 돌려준다."""

    checklist = _medication(
        staff,
        appointment,
        "/checklist",
        {"medication_status": "LIST_CONFIRMED", "medication_list": "합성 항응고제 1정"},
    )
    assert checklist.status_code == 200, checklist.text
    added = _medication(
        staff,
        appointment,
        "/items",
        {
            "medication_name": "합성 항응고제",
            "decision": {
                "decision": "HOLD",
                "hold_days": 5,
                "physician_profile_id": str(staff.doctor_id),
                "physician_confirmed": True,
            },
        },
    )
    assert added.status_code == 201, added.text
    item = added.json()["items"][0]
    notified = _medication(
        staff,
        appointment,
        f"/items/{item['item_key']}/notify",
        {"expected_revision": item["revision"]},
    )
    assert notified.status_code == 200, notified.text
    assert notified.json()["state"] == "HOLD_CONFIRMATION_REQUIRED"
    return notified.json()["items"][0]


def _ready_upper(staff: Staff) -> dict[str, object]:
    appointment = _book(staff)
    _verify(staff, appointment)
    ready = _ready(staff, appointment)
    assert ready.status_code == 200, ready.text
    assert ready.json()["state"] == "READY"
    return _appointment(staff, appointment)


def test_gate_blocks_until_verification_and_medication_are_complete(staff: Staff) -> None:
    appointment = _book(staff, procedures=COLON)
    status = _preparation(staff.viewer, appointment)
    assert status["state"] == "NOT_READY"
    assert status["can_mark_ready"] is False
    assert [(item["code"], item["satisfied"], item["state"]) for item in status["checks"]] == [
        ("VERIFICATION", False, "UNVERIFIED"),
        ("MEDICATION", False, "CHECK_REQUIRED"),
    ]

    refused = _ready(staff, appointment)
    assert refused.status_code == 409
    assert refused.json()["code"] == "PREPARATION_INCOMPLETE"
    assert "인적사항 1·2차 확인(1차 확인 전)" in refused.json()["message"]
    assert "약제 확인(복용약 확인 필요)" in refused.json()["message"]

    _verify(staff, appointment)
    held = _held_medication(staff, appointment)
    # 환자 안내까지 했어도 실제 중단 확인 전에는 준비 완료할 수 없다.
    waiting = _ready(staff, appointment)
    assert waiting.status_code == 409
    assert waiting.json()["code"] == "PREPARATION_INCOMPLETE"
    assert "실제 중단 확인 필요" in waiting.json()["message"]
    assert "인적사항" not in waiting.json()["message"]

    confirmed = _medication(
        staff,
        appointment,
        f"/items/{held['item_key']}/hold-confirmation",
        {"expected_revision": held["revision"], "confirmed_on": iso(today_in_seoul())},
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["state"] == "COMPLETE"
    assert _preparation(staff.admin, appointment)["can_mark_ready"] is True

    ready = _ready(staff, appointment)
    assert ready.status_code == 200, ready.text
    body = ready.json()
    assert body["state"] == "READY"
    assert body["can_mark_ready"] is False
    assert body["current"]["ready_by_name"] == "합성 내시경 담당"
    assert body["current"]["gate_snapshot"] == {
        "VERIFICATION": "VERIFIED",
        "MEDICATION": "COMPLETE",
    }
    assert _appointment(staff, appointment)["preparation_state"] == "READY"


def test_upper_only_appointment_needs_no_medication_review(staff: Staff) -> None:
    appointment = _ready_upper(staff)
    listed = staff.admin.get(
        "/api/appointments",
        params={"start_date": iso(BOOKING_DAY), "end_date": iso(BOOKING_DAY)},
    )
    assert listed.status_code == 200, listed.text
    assert [item["preparation_state"] for item in listed.json()["items"]] == ["READY"]

    again = _ready(staff, appointment)
    assert again.status_code == 409
    assert again.json()["code"] == "PREPARATION_ALREADY_READY"


def test_core_change_puts_ready_appointment_on_hold_and_keeps_the_record(
    staff: Staff,
) -> None:
    appointment = _ready_upper(staff)
    changed = staff.admin.patch(
        f"/api/appointments/{appointment['id']}",
        headers=_headers(staff.admin_csrf),
        json={"row_version": appointment["row_version"], "reason": "환자 요청", "start_time": "10:00"},
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["preparation_state"] == "ON_HOLD"

    status = _preparation(staff.admin, appointment)
    assert status["state"] == "ON_HOLD"
    assert status["current"] is None
    [record] = status["history"]
    assert record["is_valid"] is False
    assert record["invalidation_type"] == "CORE_CHANGED"
    assert "시작시각" in record["invalidation_reason"]
    assert record["invalidated_by_name"] == "합성 관리자"

    # 이중확인도 무효가 됐으므로 다시 확인해야 준비 완료할 수 있다.
    refused = _ready(staff, appointment)
    assert refused.status_code == 409
    assert refused.json()["code"] == "PREPARATION_INCOMPLETE"
    _verify(staff, appointment)
    assert _ready(staff, appointment).status_code == 200
    assert len(_preparation(staff.admin, appointment)["history"]) == 2


def test_patient_core_change_puts_ready_appointment_on_hold(staff: Staff) -> None:
    appointment = _ready_upper(staff)
    patient_url = f"/api/patients/{appointment['patient_id']}"
    patient = staff.admin.get(patient_url).json()
    renamed = staff.admin.patch(
        patient_url,
        headers=_headers(staff.admin_csrf),
        json={"row_version": patient["row_version"], "reason": "이름 오기 정정", "name": "합성정정환자"},
    )
    assert renamed.status_code == 200, renamed.text
    status = _preparation(staff.admin, appointment)
    assert status["state"] == "ON_HOLD"
    assert status["history"][0]["invalidation_type"] == "CORE_CHANGED"


def test_secondary_correction_puts_ready_appointment_on_hold(staff: Staff) -> None:
    appointment = _ready_upper(staff)
    base = f"/api/appointments/{appointment['id']}/verifications"
    secondary = staff.admin.get(base).json()["secondary"]
    corrected = staff.endo.post(
        f"{base}/secondary/correct",
        headers=_headers(staff.endo_csrf),
        json={"verification_id": secondary["id"], "reason": "다른 환자 화면에서 확인함"},
    )
    assert corrected.status_code == 200, corrected.text
    status = _preparation(staff.admin, appointment)
    assert status["state"] == "ON_HOLD"
    assert status["history"][0]["invalidation_type"] == "VERIFICATION_CHANGED"


def test_medication_change_puts_ready_appointment_on_hold(staff: Staff) -> None:
    appointment = _book(staff, procedures=COLON)
    _verify(staff, appointment)
    checklist = _medication(
        staff, appointment, "/checklist", {"medication_status": "NONE_CONFIRMED"}
    )
    assert checklist.status_code == 200, checklist.text
    assert _ready(staff, appointment).status_code == 200

    # 준비 완료 뒤 복용약 기록이 바뀌면 다시 확인해야 한다.
    updated = _medication(
        staff,
        appointment,
        "/checklist",
        {
            "expected_row_version": checklist.json()["checklist"]["row_version"],
            "medication_status": "LIST_CONFIRMED",
            "medication_list": "합성 항혈소판제 1정",
        },
    )
    assert updated.status_code == 200, updated.text
    status = _preparation(staff.admin, appointment)
    assert status["state"] == "ON_HOLD"
    assert status["history"][0]["invalidation_type"] == "MEDICATION_CHANGED"
    # 약제 기록 자체는 완료 상태라 사람이 다시 준비 완료하면 된다.
    assert status["can_mark_ready"] is True
    assert _ready(staff, appointment).status_code == 200


def test_withdrawal_needs_a_reason_and_returns_to_not_ready(staff: Staff) -> None:
    appointment = _ready_upper(staff)
    url = _url(appointment, "/withdraw")
    blank = staff.endo.post(url, headers=_headers(staff.endo_csrf), json={"reason": "  "})
    assert blank.status_code == 422

    withdrawn = staff.endo.post(
        url, headers=_headers(staff.endo_csrf), json={"reason": "다른 예약에 잘못 기록"}
    )
    assert withdrawn.status_code == 200, withdrawn.text
    body = withdrawn.json()
    assert body["state"] == "NOT_READY"
    assert body["history"][0]["invalidation_type"] == "WITHDRAWN"
    assert body["history"][0]["invalidation_reason"] == "다른 예약에 잘못 기록"

    again = staff.endo.post(url, headers=_headers(staff.endo_csrf), json={"reason": "중복"})
    assert again.status_code == 409
    assert again.json()["code"] == "PREPARATION_NOT_READY"


def test_permissions_csrf_and_inactive_appointments_are_enforced(staff: Staff) -> None:
    appointment = _book(staff)
    _verify(staff, appointment)
    denied = staff.desk.post(_url(appointment, "/ready"), headers=_headers(staff.desk_csrf))
    assert denied.status_code == 403
    no_csrf = staff.endo.post(_url(appointment, "/ready"), headers={"Origin": TEST_ORIGIN})
    assert no_csrf.status_code == 403
    assert _preparation(staff.viewer, appointment)["state"] == "NOT_READY"

    cancelled = staff.admin.post(
        f"/api/appointments/{appointment['id']}/cancel",
        headers=_headers(staff.admin_csrf),
        json={"row_version": _appointment(staff, appointment)["row_version"], "reason": "환자 사정"},
    )
    assert cancelled.status_code == 200, cancelled.text
    refused = _ready(staff, appointment)
    assert refused.status_code == 409
    assert refused.json()["code"] == "APPOINTMENT_NOT_ACTIVE"
    assert _preparation(staff.admin, appointment)["can_mark_ready"] is False


def test_only_one_valid_preparation_per_appointment(
    staff: Staff, session_factory: sessionmaker[Session], seeded_identity: SeededIdentity
) -> None:
    appointment = _ready_upper(staff)
    with session_factory() as db:
        db.add(
            AppointmentPreparation(
                appointment_id=UUID(str(appointment["id"])),
                is_valid=True,
                core_fingerprint="0" * 64,
                gate_snapshot={},
                ready_by_user_id=seeded_identity.user_id,
                ready_at=datetime.now(UTC),
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()


def test_role_definitions_let_endoscopy_staff_and_admin_mark_ready() -> None:
    holders = {
        code for code, (_, permissions) in ROLE_DEFINITIONS.items() if "procedure.write" in permissions
    }
    assert holders == {"ADMIN", "ENDOSCOPY_STAFF"}
