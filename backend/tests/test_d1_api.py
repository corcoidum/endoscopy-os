"""합성 데이터로 D-1 상태·이력·권한을 확인한다."""

from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.cli.seed_identity import seed_roles_and_permissions
from app.core.security import hash_password
from app.models import (
    Appointment,
    D1Attempt,
    D1Task,
    ScheduleDateOverride,
    ScheduleResource,
    User,
    UserRole,
)
from app.services.d1 import due_date, status
from tests.conftest import (
    ADMIN_PASSWORD,
    BOOKING_DAY,
    NEXT_BOOKING_DAY,
    TEST_ORIGIN,
    iso,
    login_admin,
)


@pytest.fixture
def staff(client, session_factory, test_settings):
    test_settings.d1_policy = "CALENDAR_DAY"
    with session_factory() as db:
        roles = seed_roles_and_permissions(db)
        for login_id, role in (
            ("desk.d1", "FRONT_DESK"),
            ("endo.d1", "ENDOSCOPY_STAFF"),
            ("viewer.d1", "READ_ONLY"),
        ):
            user = User(
                login_id_normalized=login_id,
                display_name=f"합성 {role}",
                password_hash=hash_password(ADMIN_PASSWORD),
                is_active=True,
                must_change_password=False,
            )
            user.role_assignments = [UserRole(role=roles[role])]
            db.add(user)
        db.commit()
    result = {}
    for login_id in ("admin.test", "desk.d1", "endo.d1", "viewer.d1"):
        account = TestClient(client.app, base_url="https://testserver")
        logged = account.post(
            "/api/auth/login",
            headers={"Origin": TEST_ORIGIN},
            json={"login_id": login_id, "password": ADMIN_PASSWORD},
        )
        assert logged.status_code == 200
        result[login_id] = (
            account,
            logged.json()["csrf_token"],
            logged.json()["user"]["id"],
        )
    return result


def headers(csrf):
    return {"Origin": TEST_ORIGIN, "X-CSRF-Token": csrf}


def book(staff, colon=False):
    client, csrf, _ = staff["admin.test"]
    patient = client.post(
        "/api/patients",
        headers=headers(csrf),
        json={
            "chart_number": "SYN-D1-001",
            "name": "합성전일환자",
            "birth_date": "1980-03-03",
            "sex": "FEMALE",
        },
    )
    assert patient.status_code == 201, patient.text
    response = client.post(
        "/api/appointments",
        headers=headers(csrf),
        json={
            "patient_id": patient.json()["patient"]["id"],
            "service_date": iso(BOOKING_DAY),
            "start_time": "09:00",
            "care_type": "GENERAL",
            "procedures": [
                {
                    "procedure_code": "COLON" if colon else "UPPER",
                    "sedation_mode": "NON_SEDATED",
                }
            ],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def url(appointment, suffix=""):
    return f"/api/appointments/{appointment['id']}/d1{suffix}"


def draft(task, user_id, **values):
    return {
        "task_id": task["id"],
        "version": task["version"],
        "expected_fingerprint": task["write_fingerprint"],
        "contact": "UNREACHABLE",
        "intent": "UNKNOWN",
        "state": "RECONTACT_REQUIRED",
        "assignee_user_id": user_id,
        "attempted_at": (datetime.now(UTC) - timedelta(minutes=1)).isoformat(),
        "recall_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        "memo": "합성 재연락 메모",
        **values,
    }


def complete(task, user_id, **values):
    return draft(
        task,
        user_id,
        **{
            "contact": "PHONE",
            "intent": "PROCEED",
            "state": "COMPLETED",
            "fasting_confirmed": True,
            "medication_confirmed": True,
            "arrival_confirmed": True,
            "recall_at": None,
            **values,
        },
    )


def test_policy_unset_never_creates_or_assumes_date(
    client, session_factory, test_settings
):
    with session_factory() as db:
        seed_roles_and_permissions(db)
        db.commit()
    logged = login_admin(client)
    fake_staff = {"admin.test": (client, logged["csrf_token"], logged["user"]["id"])}
    appointment = book(fake_staff)
    result = client.get(url(appointment)).json()
    assert result["state"] == "POLICY_UNSET" and result["due_date"] is None
    assert result["current"] is None
    assert (
        client.post(
            url(appointment, "/task"), headers=headers(logged["csrf_token"])
        ).status_code
        == 409
    )
    assert client.get("/api/d1/queue").json()["warning"]
    with session_factory() as db:
        assert not db.scalars(select(D1Task)).all()


def test_both_date_policies_monday_and_approved_holiday(
    session_factory, seeded_identity
):
    monday = date(2026, 10, 19)
    with session_factory() as db:
        assert due_date(db, monday, "CALENDAR_DAY") == date(2026, 10, 18)
        assert due_date(db, monday, "PREVIOUS_OPERATION_DAY") == date(2026, 10, 17)
        holiday = ScheduleDateOverride(
            service_date=date(2026, 10, 17),
            rule_type="CLOSED",
            status="APPROVED",
            reason="합성 휴진",
            requested_by_user_id=seeded_identity.user_id,
            approved_by_user_id=seeded_identity.user_id,
            approved_at=datetime.now(UTC),
            resource_id=db.scalar(select(ScheduleResource.id)),
        )
        db.add(holiday)
        db.flush()
        assert due_date(db, monday, "PREVIOUS_OPERATION_DAY") == date(2026, 10, 16)
        holiday.status = "PENDING"
        holiday.approved_by_user_id = None
        holiday.approved_at = None
        db.flush()
        assert due_date(db, monday, "PREVIOUS_OPERATION_DAY") == date(2026, 10, 17)


def test_recontact_complete_history_and_independent_reservation(staff, session_factory):
    appointment = book(staff)
    client, csrf, user_id = staff["desk.d1"]
    initial = client.get(url(appointment)).json()
    task = initial["current"]
    assert task and task["version"] == 0
    # 반복 생성은 기존 업무를 반환한다.
    assert (
        client.post(url(appointment, "/task"), headers=headers(csrf)).json()["current"][
            "id"
        ]
        == task["id"]
    )
    response = client.post(
        url(appointment, "/attempts"), headers=headers(csrf), json=draft(task, user_id)
    )
    assert response.status_code == 200, response.text
    assert response.json()["state"] == "RECONTACT_REQUIRED"
    next_task = response.json()["current"]
    # 같은 화면에서 보낸 중복·동시 기록은 재시도 Append로 오인하지 않는다.
    stale = client.post(
        url(appointment, "/attempts"), headers=headers(csrf), json=draft(task, user_id)
    )
    assert stale.status_code == 409 and stale.json()["code"] == "D1_STALE"
    response = client.post(
        url(appointment, "/attempts"),
        headers=headers(csrf),
        json=complete(next_task, user_id),
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["state"] == "COMPLETED" and len(result["current"]["attempts"]) == 2
    assert result["current"]["attempts"][0]["confirmed_at"]
    assert result["current"]["attempts"][1]["memo"] == "합성 재연락 메모"
    assert result["appointment"]["workflow_state"] == "BOOKED"
    assert result["appointment"]["row_version"] == appointment["row_version"]
    assert result["appointment"]["preparation_state"] == "NOT_READY"
    queue = client.get(
        f"/api/d1/queue?work_date={iso(BOOKING_DAY - timedelta(days=1))}"
    ).json()
    assert len(queue["items"]) == 1 and queue["items"][0]["risk_reasons"] == []
    with session_factory() as db:
        assert len(db.scalars(select(D1Task)).all()) == 1
        assert len(db.scalars(select(D1Attempt)).all()) == 2


@pytest.mark.parametrize(
    "values,code",
    [
        ({"recall_at": None}, "D1_RECONTACT_REQUIRED"),
        ({"recall_at": "2020-01-01T00:00:00+09:00"}, "D1_RECONTACT_REQUIRED"),
        ({"attempted_at": "2099-01-01T00:00:00+09:00"}, "D1_TIME_INVALID"),
        ({"state": "IN_PROGRESS"}, "D1_RECONTACT_REQUIRED"),
    ],
)
def test_invalid_recontact_is_not_saved(staff, session_factory, values, code):
    appointment = book(staff)
    client, csrf, user_id = staff["desk.d1"]
    task = client.get(url(appointment)).json()["current"]
    response = client.post(
        url(appointment, "/attempts"),
        headers=headers(csrf),
        json=draft(task, user_id, **values),
    )
    assert response.status_code == 422 and response.json()["code"] == code
    with session_factory() as db:
        assert not db.scalars(select(D1Attempt)).all()


def test_completion_cannot_skip_checklist_or_medication(staff):
    appointment = book(staff, colon=True)
    client, csrf, user_id = staff["desk.d1"]
    task = client.get(url(appointment)).json()["current"]
    for changes in (
        {"bowel_prep_confirmed": False},
        {"bowel_prep_confirmed": True},
        {"contact": "SMS", "bowel_prep_confirmed": True},
    ):
        response = client.post(
            url(appointment, "/attempts"),
            headers=headers(csrf),
            json=complete(task, user_id, **changes),
        )
        assert (
            response.status_code == 422
            and response.json()["code"] == "D1_CHECKLIST_INCOMPLETE"
        )
    admin, admin_csrf, _ = staff["admin.test"]
    check = admin.put(
        f"/api/appointments/{appointment['id']}/medication-review/checklist",
        headers=headers(admin_csrf),
        json={"medication_status": "NONE_CONFIRMED", "emr_recorded": True},
    )
    assert check.status_code == 200, check.text
    stale = client.post(
        url(appointment, "/attempts"),
        headers=headers(csrf),
        json=complete(task, user_id, bowel_prep_confirmed=True),
    )
    assert stale.status_code == 409
    task = client.get(url(appointment)).json()["current"]
    response = client.post(
        url(appointment, "/attempts"),
        headers=headers(csrf),
        json=complete(task, user_id, bowel_prep_confirmed=True),
    )
    assert response.status_code == 200, response.text


def test_permission_csrf_and_active_assignee(staff):
    appointment = book(staff)
    admin, csrf, admin_id = staff["admin.test"]
    task = admin.get(url(appointment)).json()["current"]
    endo, endo_csrf, _ = staff["endo.d1"]
    assert endo.get(url(appointment)).status_code == 200
    assert (
        endo.post(
            url(appointment, "/attempts"),
            headers=headers(endo_csrf),
            json=draft(task, admin_id),
        ).status_code
        == 403
    )
    viewer, _, viewer_id = staff["viewer.d1"]
    assert viewer.get(url(appointment)).status_code == 403
    assert (
        admin.post(
            url(appointment, "/attempts"), json=draft(task, admin_id)
        ).status_code
        == 403
    )
    response = admin.post(
        url(appointment, "/attempts"),
        headers=headers(csrf),
        json=draft(task, viewer_id),
    )
    assert response.status_code == 422


def test_change_cancel_and_risk_queue_preserve_attempts(
    staff, session_factory, test_settings
):
    appointment = book(staff)
    admin, csrf, user_id = staff["admin.test"]
    task = admin.get(url(appointment)).json()["current"]
    saved = admin.post(
        url(appointment, "/attempts"),
        headers=headers(csrf),
        json=draft(task, user_id, intent="CANCEL"),
    )
    assert saved.status_code == 200, saved.text
    result = admin.get(
        f"/api/d1/queue?work_date={iso(BOOKING_DAY - timedelta(days=1))}"
    ).json()
    assert "예약 취소 요청" in result["items"][0]["risk_reasons"]
    assert result["items"][0]["current"]["attempts"][0]["assignee_name"]
    changed = admin.patch(
        f"/api/appointments/{appointment['id']}",
        headers=headers(csrf),
        json={
            "row_version": 1,
            "reason": "합성 일정 변경",
            "service_date": iso(NEXT_BOOKING_DAY),
        },
    )
    assert changed.status_code == 200, changed.text
    result = admin.get(url(appointment)).json()
    assert len(result["history"]) == 2
    assert result["current"]["id"] != task["id"]
    old = next(item for item in result["history"] if item["id"] == task["id"])
    assert old["ended_reason"] == "APPOINTMENT_CHANGED" and len(old["attempts"]) == 1
    stale = admin.post(
        url(appointment, "/attempts"), headers=headers(csrf), json=draft(task, user_id)
    )
    assert stale.status_code == 409
    cancelled = admin.post(
        f"/api/appointments/{appointment['id']}/cancel",
        headers=headers(csrf),
        json={
            "row_version": changed.json()["row_version"],
            "reason": "합성 취소 요청 처리",
        },
    )
    assert cancelled.status_code == 200
    assert admin.get(url(appointment)).json()["state"] == "ENDED"
    assert not admin.get(f"/api/d1/queue?work_date={iso(NEXT_BOOKING_DAY)}").json()[
        "items"
    ]
    with session_factory() as db:
        assert len(db.scalars(select(D1Attempt)).all()) == 1


def test_core_change_reopens_risk_without_rewriting_completed_attempt(
    staff, session_factory, test_settings
):
    appointment = book(staff)
    admin, csrf, user_id = staff["admin.test"]
    task = admin.get(url(appointment)).json()["current"]
    response = admin.post(
        url(appointment, "/attempts"),
        headers=headers(csrf),
        json=complete(task, user_id),
    )
    assert response.status_code == 200
    with session_factory() as db:
        loaded = db.get(Appointment, UUID(appointment["id"]))
        loaded.patient.name = "합성정정환자"
        db.commit()
        result = status(db, loaded.id, test_settings)
        assert result.state == "RE_REVIEW_REQUIRED" and result.risk_reasons
        assert result.current.attempts[0].state == "COMPLETED"


def test_same_exam_date_keeps_one_task_and_closed_revision_history(
    staff, session_factory
):
    appointment = book(staff)
    admin, csrf, user_id = staff["admin.test"]
    task = admin.get(url(appointment)).json()["current"]
    saved = admin.post(
        url(appointment, "/attempts"),
        headers=headers(csrf),
        json=complete(task, user_id),
    )
    assert saved.status_code == 200
    # 날짜는 그대로 두고 시각을 바꾸면 같은 업무의 이전 일정 확인만 이력으로 종료한다.
    changed = admin.patch(
        f"/api/appointments/{appointment['id']}",
        headers=headers(csrf),
        json={"row_version": 1, "reason": "합성 시각 변경", "start_time": "09:30"},
    )
    assert changed.status_code == 200, changed.text
    result = admin.get(url(appointment)).json()
    assert result["state"] == "RE_REVIEW_REQUIRED"
    assert result["current"]["id"] == task["id"]
    assert result["current"]["closures"][0]["appointment_version"] == 1
    assert result["current"]["attempts"][0]["state"] == "COMPLETED"
    with session_factory() as db:
        assert len(db.scalars(select(D1Task)).all()) == 1


def test_medication_revision_reopens_completed_d1_and_overdue_recall_is_risk(
    staff, session_factory, test_settings
):
    appointment = book(staff, colon=True)
    admin, csrf, user_id = staff["admin.test"]
    medication_path = (
        f"/api/appointments/{appointment['id']}/medication-review/checklist"
    )
    check = admin.put(
        medication_path,
        headers=headers(csrf),
        json={"medication_status": "NONE_CONFIRMED", "emr_recorded": True},
    )
    assert check.status_code == 200
    task = admin.get(url(appointment)).json()["current"]
    completed = admin.post(
        url(appointment, "/attempts"),
        headers=headers(csrf),
        json=complete(task, user_id, bowel_prep_confirmed=True),
    )
    assert completed.status_code == 200
    next_check = admin.put(
        medication_path,
        headers=headers(csrf),
        json={
            "expected_row_version": check.json()["checklist"]["row_version"],
            "medication_status": "UNCHECKED",
            "emr_recorded": False,
        },
    )
    assert next_check.status_code == 200, next_check.text
    updated = admin.get(url(appointment)).json()
    assert updated["state"] == "RE_REVIEW_REQUIRED"
    callback = admin.post(
        url(appointment, "/attempts"),
        headers=headers(csrf),
        json=draft(updated["current"], user_id),
    )
    assert callback.status_code == 200
    with session_factory() as db:
        result = status(
            db,
            UUID(appointment["id"]),
            test_settings,
            now=datetime.now(UTC) + timedelta(hours=2),
        )
        assert "재연락 예정시각 경과" in result.risk_reasons
        assert "약제 확인 미완료" in result.risk_reasons
