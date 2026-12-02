"""PRO-003 API tests; appointments and staff are entirely synthetic."""

from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.cli.seed_appointments import seed_synthetic_appointments
from app.cli.seed_patients import seed_synthetic_patients
from app.core.clock import today_in_seoul
from app.core.config import Settings
from app.models import Appointment
from tests.conftest import TEST_ORIGIN
from tests.test_preparations_api import Staff, _headers
from tests.test_preparations_api import app as app
from tests.test_preparations_api import staff as staff


@pytest.fixture
def execution_case(
    staff: Staff, session_factory: sessionmaker[Session], test_settings: Settings
) -> tuple[str, dict[str, object]]:
    today = today_in_seoul()
    day = today - timedelta(days=today.weekday() + 7)
    with session_factory() as db:
        seed_synthetic_patients(db, test_settings)
        result = seed_synthetic_appointments(db, start_date=day, end_date=day)
        assert result.created == 3, result
        paired = next(
            row for row in db.scalars(select(Appointment)).all() if len(row.procedures) == 2
        )
        appointment_id = paired.id
        version = paired.row_version
        db.commit()
    return f"/api/appointments/{appointment_id}", {
        "row_version": version,
        "started_at": f"{day}T10:32:00+09:00",
        "ended_at": f"{day}T10:40:00+09:00",
        "upper_outcome": "COMPLETED",
        "colon_outcome": "NOT_PERFORMED",
        "memo": "합성 메모",
    }


def test_partial_preserves_plan_and_hides_notes(
    staff: Staff, execution_case: tuple[str, dict[str, object]]
) -> None:
    booking, payload = execution_case
    path = f"{booking}/execution"
    assert staff.viewer.get(path).json() is None
    before = staff.admin.get(booking).json()
    saved = staff.endo.post(path, headers=_headers(staff.endo_csrf), json=payload)
    assert saved.status_code == 201, saved.text
    assert saved.json()["status"] == "PARTIAL"
    assert saved.json()["upper_outcome"] == "COMPLETED"
    assert saved.json()["colon_outcome"] == "NOT_PERFORMED"
    assert staff.endo.get(path).json()["memo"] == "합성 메모"
    assert staff.viewer.get(path).json()["memo"] is None

    after = staff.admin.get(booking).json()
    assert after["execution_status"] == "PARTIAL"
    assert after["procedures"] == before["procedures"]
    assert after["row_version"] == before["row_version"]
    assert after["workflow_state"] == before["workflow_state"]
    assert after["start_time"] == before["start_time"]
    duplicate = staff.endo.post(path, headers=_headers(staff.endo_csrf), json=payload)
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "PROCEDURE_ALREADY_RECORDED"
    cancel = staff.admin.post(
        f"{booking}/cancel", headers=_headers(staff.admin_csrf),
        json={"row_version": before["row_version"], "reason": "합성 취소 요청"},
    )
    assert cancel.status_code == 409, cancel.text
    assert cancel.json()["code"] == "APPOINTMENT_HAS_EXECUTION"


def test_backend_rejects_invalid_cases_before_persisting(
    staff: Staff, execution_case: tuple[str, dict[str, object]]
) -> None:
    booking, payload = execution_case
    path = f"{booking}/execution"
    assert staff.desk.post(path, headers=_headers(staff.desk_csrf), json=payload).status_code == 403
    assert staff.endo.post(path, headers={"Origin": TEST_ORIGIN}, json=payload).status_code == 403
    for overrides in [
        {"ended_at": payload["started_at"]},
        {"started_at": str(payload["started_at"])[:-6]},
        {"colon_outcome": None},
        {"upper_outcome": "NOT_PERFORMED"},
        {"upper_outcome": "ABORTED", "interruption_reason": "  "},
        {"bowel_preparation": "ADEQUATE"},
        {"ended_at": "2999-01-01T10:40:00+09:00"},
    ]:
        response = staff.endo.post(
            path, headers=_headers(staff.endo_csrf), json={**payload, **overrides}
        )
        assert response.status_code == 422, (overrides, response.text)
    stale = staff.endo.post(path, headers=_headers(staff.endo_csrf), json={**payload, "row_version": 999})
    assert stale.status_code == 409, stale.text
    assert staff.endo.get(path).json() is None


@pytest.mark.parametrize(("overrides", "status"), [
    ({"upper_outcome": "ABORTED", "interruption_reason": "합성 중단"}, "ABORTED"),
    ({"colon_outcome": "COMPLETED", "bowel_preparation": "NOT_ASSESSED"}, "COMPLETED"),
])
def test_terminal_outcomes(
    staff: Staff, execution_case: tuple[str, dict[str, object]],
    overrides: dict[str, str], status: str,
) -> None:
    booking, payload = execution_case
    path = f"{booking}/execution"
    response = staff.endo.post(path, headers=_headers(staff.endo_csrf), json={**payload, **overrides})
    assert response.status_code == 201, response.text
    assert staff.endo.get(path).json()["status"] == status
    if status == "ABORTED":
        assert staff.endo.get(path).json()["interruption_reason"] == "합성 중단"
        assert staff.viewer.get(path).json()["interruption_reason"] is None
