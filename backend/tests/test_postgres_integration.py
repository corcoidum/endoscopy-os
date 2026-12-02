"""실제 PostgreSQL에서만 확인할 수 있는 Migration·동시성·Timezone 통합 Test.

`TEST_POSTGRES_URL`(비어 있어도 되는 시험 전용 Database의 superuser URL)이 없으면
건너뛴다. 이 Test는 대상 Database의 `public`·`iam` Schema를 지우고 다시 만든다.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from collections.abc import Generator, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.cli.seed_identity import seed_roles_and_permissions, seed_schedule_resource
from app.core.config import Settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models import MedicationItem, StaffProfile, User, UserRole
from tests.conftest import ADMIN_PASSWORD, BOOKING_DAY, TEST_ORIGIN, iso

POSTGRES_URL = os.environ.get("TEST_POSTGRES_URL")
PROJECT_ROOT = Path(__file__).resolve().parents[2]
# `user_sessions.created_ip`가 PostgreSQL `inet`이므로 실제 IP 형식을 쓴다.
LOCAL_CLIENT = ("127.0.0.1", 50000)
UPPER =[{"procedure_code": "UPPER", "sedation_mode": "SEDATED"}]
COLON = [{"procedure_code": "COLON", "sedation_mode": "NON_SEDATED"}]

pytestmark = pytest.mark.skipif(
    POSTGRES_URL is None,
    reason="TEST_POSTGRES_URL이 없어 PostgreSQL 통합 Test를 건너뜁니다.",
)


def _alembic(*arguments: str) -> None:
    environment = os.environ.copy()
    environment.update(
        {"APP_ENV": "test", "DATABASE_URL": str(POSTGRES_URL), "PYTHONIOENCODING": "utf-8"}
    )
    completed = subprocess.run(
        [sys.executable, "-m", "alembic", *arguments],
        cwd=PROJECT_ROOT,
        env=environment,
        capture_output=True,
        # Windows 한국어 로캘(cp949)에서도 한국어 Migration 설명을 깨지 않고 읽는다.
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=120,
    )
    assert completed.returncode == 0, completed.stderr


@pytest.fixture(scope="module")
def postgres_session_factory() -> Iterator[sessionmaker[Session]]:
    reset_engine = create_engine(str(POSTGRES_URL), isolation_level="AUTOCOMMIT")
    with reset_engine.connect() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS iam CASCADE"))
        connection.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    reset_engine.dispose()

    _alembic("upgrade", "head")
    # 최신 Migration의 Downgrade와 재적용도 실제 PostgreSQL에서 확인한다.
    _alembic("downgrade", "20260915_0004")
    _alembic("upgrade", "head")

    # 서버 기본 Timezone과 무관하게 동작하는지 보기 위해 Session을 UTC로 고정한다.
    engine = create_engine(
        str(POSTGRES_URL), connect_args={"options": "-c timezone=UTC"}
    )
    factory = sessionmaker(
        bind=engine, class_=Session, expire_on_commit=False, autoflush=False
    )
    with factory() as db:
        roles = seed_roles_and_permissions(db)
        seed_schedule_resource(db)
        admin = User(
            login_id_normalized="admin.test",
            password_hash=hash_password(ADMIN_PASSWORD),
            display_name="합성 관리자",
            is_active=True,
            must_change_password=False,
        )
        admin.role_assignments = [UserRole(role=roles["ADMIN"])]
        db.add(admin)
        db.commit()
    try:
        yield factory
    finally:
        engine.dispose()


@pytest.fixture
def postgres_app(postgres_session_factory: sessionmaker[Session]) -> FastAPI:
    with postgres_session_factory() as db:
        db.execute(
            text(
                "TRUNCATE appointment_history_events, appointment_procedures, "
                "appointment_additional_exams, "
                "patient_verifications, appointment_preparations, medication_items, "
                "medication_review_revisions, "
                "medication_reviews, appointments, schedule_additional_slots, "
                "schedule_date_overrides, patient_history_events, "
                "patients CASCADE"
            )
        )
        db.commit()

    app = create_app(
        Settings(
            environment="test",
            database_url=str(POSTGRES_URL),
            session_cookie_name="clinic_session_test",
            session_cookie_secure=False,
            allowed_origins=(TEST_ORIGIN,),
            allowed_hosts=("testserver",),
            enforce_internal_subnet=False,
            bind_session_to_ip=False,
        )
    )

    def override_get_db() -> Generator[Session]:
        with postgres_session_factory() as db:
            try:
                yield db
            except Exception:
                db.rollback()
                raise

    app.dependency_overrides[get_db] = override_get_db
    return app


def _login(client: TestClient) -> str:
    response = client.post(
        "/api/auth/login",
        headers={"Origin": TEST_ORIGIN},
        json={"login_id": "admin.test", "password": ADMIN_PASSWORD},
    )
    assert response.status_code == 200, response.text
    return str(response.json()["csrf_token"])


def _headers(csrf_token: str) -> dict[str, str]:
    return {"Origin": TEST_ORIGIN, "X-CSRF-Token": csrf_token}


def _create_patient(client: TestClient, csrf_token: str) -> str:
    response = client.post(
        "/api/patients",
        headers=_headers(csrf_token),
        json={
            "chart_number": "SYN-PG-001",
            "name": "합성통합환자",
            "birth_date": "1970-01-01",
            "sex": "FEMALE",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["patient"]["id"]


def _booking(patient_id: str, start_time: str, procedures: list[dict[str, str]]) -> dict[str, object]:
    return {
        "patient_id": patient_id,
        "service_date": iso(BOOKING_DAY),
        "start_time": start_time,
        "care_type": "GENERAL",
        "procedures": procedures,
    }


def test_migrations_leave_no_drift_from_orm_metadata(
    postgres_session_factory: sessionmaker[Session],
) -> None:
    """손으로 쓴 Migration과 ORM metadata가 어긋나면 실패한다.

    SQLite Test는 `Base.metadata`로 Schema를 만들기 때문에 Migration에만 있거나
    Model에만 있는 제약을 볼 수 없다. 실제 PostgreSQL에 Migration을 적용한 뒤
    Alembic의 autogenerate 비교로 그 차이를 잡는다.
    """

    engine = create_engine(str(POSTGRES_URL))
    try:
        with engine.connect() as connection:
            context = MigrationContext.configure(
                connection,
                opts={"compare_type": True, "include_schemas": True},
            )
            differences = compare_metadata(context, Base.metadata)
    finally:
        engine.dispose()

    assert differences == [], differences


def test_concurrent_bookings_for_same_slot_allow_only_one(
    postgres_app: FastAPI,
) -> None:
    with (
        TestClient(postgres_app, base_url="https://testserver", client=LOCAL_CLIENT) as first,
        TestClient(postgres_app, base_url="https://testserver", client=LOCAL_CLIENT) as second,
    ):
        first_csrf = _login(first)
        second_csrf = _login(second)
        patient_id = _create_patient(first, first_csrf)
        barrier = threading.Barrier(2)
        status_codes: list[int] = []
        lock = threading.Lock()

        def book(client: TestClient, csrf_token: str) -> None:
            barrier.wait()
            response = client.post(
                "/api/appointments",
                headers=_headers(csrf_token),
                json=_booking(patient_id, "09:00", COLON),
            )
            with lock:
                status_codes.append(response.status_code)

        threads = [
            threading.Thread(target=book, args=(first, first_csrf)),
            threading.Thread(target=book, args=(second, second_csrf)),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=60)

        assert sorted(status_codes) == [201, 409]
        listing = first.get(
            "/api/appointments",
            params={"start_date": iso(BOOKING_DAY), "end_date": iso(BOOKING_DAY)},
        )
        assert listing.json()["total"] == 1


def test_times_stay_in_seoul_when_database_session_uses_utc(
    postgres_app: FastAPI,
) -> None:
    with TestClient(postgres_app, base_url="https://testserver", client=LOCAL_CLIENT) as client:
        csrf_token = _login(client)
        patient_id = _create_patient(client, csrf_token)
        booked = client.post(
            "/api/appointments",
            headers=_headers(csrf_token),
            json=_booking(patient_id, "09:00", COLON),
        )
        assert booked.status_code == 201, booked.text
        assert booked.json()["start_time"] == "09:00:00"

        overlap = client.post(
            "/api/appointments",
            headers=_headers(csrf_token),
            json=_booking(patient_id, "09:30", UPPER),
        )
        assert overlap.status_code == 409
        assert overlap.json()["code"] == "TIME_CONFLICT"

        availability = client.get(
            "/api/appointments/availability",
            params=[("service_date", iso(BOOKING_DAY)), ("procedures", "UPPER")],
        )
        assert availability.json()["slots"][0]["start_time"] == "10:00:00"

        changed = client.patch(
            f"/api/appointments/{booked.json()['id']}",
            headers=_headers(csrf_token),
            json={"row_version": 1, "reason": "시간 변경", "start_time": "10:00"},
        )
        assert changed.status_code == 200, changed.text
        assert changed.json()["start_time"] == "10:00:00"


def _verification_status(client: TestClient, appointment_id: str) -> dict[str, object]:
    response = client.get(f"/api/appointments/{appointment_id}/verifications")
    assert response.status_code == 200, response.text
    return response.json()


def _race(first, second) -> tuple[int, int]:
    """두 요청을 Barrier로 동시에 출발시키고 각 응답 상태를 돌려준다."""

    barrier = threading.Barrier(2)
    results: dict[str, int] = {}

    def run(name: str, action) -> None:
        barrier.wait()
        results[name] = action().status_code

    threads = [
        threading.Thread(target=run, args=("first", first)),
        threading.Thread(target=run, args=("second", second)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    return results["first"], results["second"]


def _valid_verifications(
    factory: sessionmaker[Session], appointment_id: str
) -> list[tuple[str, str]]:
    with factory() as db:
        return [
            (row.stage, row.snapshot_hash)
            for row in db.execute(
                text(
                    "SELECT stage, snapshot_hash FROM patient_verifications "
                    "WHERE appointment_id = :id AND is_valid"
                ),
                {"id": appointment_id},
            )
        ]


def test_valid_verification_is_unique_per_stage_in_postgres(
    postgres_session_factory: sessionmaker[Session],
) -> None:
    with postgres_session_factory() as db:
        definition = db.execute(
            text(
                "SELECT indexdef FROM pg_indexes "
                "WHERE indexname = 'uq_patient_verifications_valid_stage'"
            )
        ).scalar_one()
    assert "UNIQUE" in definition
    assert "WHERE is_valid" in definition


def test_concurrent_duplicate_primary_keeps_one_valid_record(
    postgres_app: FastAPI,
    postgres_session_factory: sessionmaker[Session],
) -> None:
    with (
        TestClient(postgres_app, base_url="https://testserver", client=LOCAL_CLIENT) as first,
        TestClient(postgres_app, base_url="https://testserver", client=LOCAL_CLIENT) as second,
    ):
        first_csrf, second_csrf = _login(first), _login(second)
        patient_id = _create_patient(first, first_csrf)
        booked = first.post(
            "/api/appointments",
            headers=_headers(first_csrf),
            json=_booking(patient_id, "09:00", COLON),
        )
        appointment_id = booked.json()["id"]
        fingerprint = _verification_status(first, appointment_id)["fingerprint"]
        url = f"/api/appointments/{appointment_id}/verifications/primary"
        body = {"expected_fingerprint": fingerprint, "method": "IN_PERSON"}

        statuses = _race(
            lambda: first.post(url, headers=_headers(first_csrf), json=body),
            lambda: second.post(url, headers=_headers(second_csrf), json=body),
        )

    assert sorted(statuses) == [201, 409]
    assert [stage for stage, _ in _valid_verifications(postgres_session_factory, appointment_id)] == [
        "PRIMARY"
    ]


@pytest.mark.parametrize("change", ["appointment_time", "patient_name"])
def test_verification_racing_a_core_change_never_keeps_a_stale_record(
    postgres_app: FastAPI,
    postgres_session_factory: sessionmaker[Session],
    change: str,
) -> None:
    """확인과 핵심정보 변경이 동시에 와도, 현재 정보와 다른 유효 확인이 남지 않는다."""

    with (
        TestClient(postgres_app, base_url="https://testserver", client=LOCAL_CLIENT) as verifier,
        TestClient(postgres_app, base_url="https://testserver", client=LOCAL_CLIENT) as editor,
    ):
        verifier_csrf, editor_csrf = _login(verifier), _login(editor)
        patient_id = _create_patient(editor, editor_csrf)
        booked = editor.post(
            "/api/appointments",
            headers=_headers(editor_csrf),
            json=_booking(patient_id, "09:00", COLON),
        )
        appointment_id = booked.json()["id"]
        fingerprint = _verification_status(verifier, appointment_id)["fingerprint"]

        def verify():
            return verifier.post(
                f"/api/appointments/{appointment_id}/verifications/primary",
                headers=_headers(verifier_csrf),
                json={"expected_fingerprint": fingerprint, "method": "IN_PERSON"},
            )

        def edit():
            if change == "appointment_time":
                return editor.patch(
                    f"/api/appointments/{appointment_id}",
                    headers=_headers(editor_csrf),
                    json={"row_version": 1, "reason": "동시성 시험", "start_time": "10:00"},
                )
            return editor.patch(
                f"/api/patients/{patient_id}",
                headers=_headers(editor_csrf),
                json={"row_version": 1, "reason": "동시성 시험", "name": "합성동시정정"},
            )

        verify_status, edit_status = _race(verify, edit)
        status = _verification_status(verifier, appointment_id)

    assert edit_status == 200
    # 확인이 먼저 끝났으면 변경이 그것을 무효화하고, 변경이 먼저면 확인이 거절된다.
    assert (verify_status, status["state"]) in {
        (201, "REVERIFY_REQUIRED"),
        (409, "UNVERIFIED"),
    }
    for _, snapshot_hash in _valid_verifications(postgres_session_factory, appointment_id):
        assert snapshot_hash == status["fingerprint"]


def test_upgrade_grants_primary_permission_to_existing_roles(
    postgres_session_factory: sessionmaker[Session],
) -> None:
    """이미 Role이 Seed된 Database에도 0008 Migration이 1차 확인 권한을 부여한다."""

    query = text(
        "SELECT r.code FROM iam.role_permissions rp "
        "JOIN iam.roles r ON r.id = rp.role_id "
        "JOIN iam.permissions p ON p.id = rp.permission_id "
        "WHERE p.code = 'verification.primary' ORDER BY r.code"
    )
    _alembic("downgrade", "20260918_0007")
    with postgres_session_factory() as db:
        assert db.execute(query).scalars().all() == []
    _alembic("upgrade", "head")
    with postgres_session_factory() as db:
        assert db.execute(query).scalars().all() == ["ADMIN", "FRONT_DESK"]


def _medication_url(appointment_id: str, suffix: str = "") -> str:
    return f"/api/appointments/{appointment_id}/medication-review{suffix}"


def _doctor(factory: sessionmaker[Session]) -> str:
    with factory() as db:
        profile = StaffProfile(display_name="합성 원장", staff_type="DOCTOR", is_active=True)
        db.add(profile)
        db.commit()
        return str(profile.id)


def _colon_with_checklist(client: TestClient, csrf_token: str, **checklist: object) -> str:
    patient_id = _create_patient(client, csrf_token)
    booked = client.post(
        "/api/appointments",
        headers=_headers(csrf_token),
        json=_booking(patient_id, "09:00", COLON),
    )
    assert booked.status_code == 201, booked.text
    appointment_id = str(booked.json()["id"])
    saved = client.put(
        _medication_url(appointment_id, "/checklist"),
        headers=_headers(csrf_token),
        json={"medication_status": "LIST_CONFIRMED", "medication_list": "합성약 1정", **checklist},
    )
    assert saved.status_code == 200, saved.text
    return appointment_id


def test_medication_texts_are_encrypted_at_rest(
    postgres_app: FastAPI,
    postgres_session_factory: sessionmaker[Session],
) -> None:
    doctor_id = _doctor(postgres_session_factory)
    with TestClient(postgres_app, base_url="https://testserver", client=LOCAL_CLIENT) as client:
        csrf = _login(client)
        appointment_id = _colon_with_checklist(
            client,
            csrf,
            medication_list="합성비밀약 1정 아침",
            surgery_history="합성수술력 기록",
        )
        added = client.post(
            _medication_url(appointment_id, "/items"),
            headers=_headers(csrf),
            json={
                "medication_name": "합성비밀약",
                "decision": {
                    "decision": "CONTINUE",
                    "rationale": "합성지속사유",
                    "physician_profile_id": doctor_id,
                    "physician_confirmed": True,
                },
            },
        )
        assert added.status_code == 201, added.text
        review = client.get(_medication_url(appointment_id)).json()

    # 화면에는 복호화한 값이 돌아온다.
    assert review["checklist"]["medication_list"] == "합성비밀약 1정 아침"
    assert review["items"][0]["medication_name"] == "합성비밀약"
    assert review["items"][0]["rationale"] == "합성지속사유"
    assert review["checklist_history"][0]["snapshot"]["surgery_history"] == "합성수술력 기록"
    # Database에는 평문이 남지 않는다.
    with postgres_session_factory() as db:
        stored = [
            *db.execute(
                text(
                    "SELECT medication_list_ciphertext, surgery_history_ciphertext "
                    "FROM medication_reviews"
                )
            ).one(),
            *db.execute(
                text("SELECT medication_name_ciphertext, rationale_ciphertext FROM medication_items")
            ).one(),
            db.execute(text("SELECT snapshot_ciphertext FROM medication_review_revisions")).scalar_one(),
        ]
    for value in stored:
        for plain in ("합성비밀약", "합성수술력", "합성지속사유"):
            assert plain.encode("utf-8") not in bytes(value)


def test_active_medication_revision_is_unique_in_postgres(
    postgres_app: FastAPI,
    postgres_session_factory: sessionmaker[Session],
) -> None:
    with TestClient(postgres_app, base_url="https://testserver", client=LOCAL_CLIENT) as client:
        csrf = _login(client)
        appointment_id = _colon_with_checklist(client, csrf)
        added = client.post(
            _medication_url(appointment_id, "/items"),
            headers=_headers(csrf),
            json={"medication_name": "합성 검토약"},
        )
        assert added.status_code == 201, added.text

    with postgres_session_factory() as db:
        current = db.scalar(select(MedicationItem))
        assert current is not None
        db.add(
            MedicationItem(
                review_id=current.review_id,
                item_key=current.item_key,
                revision=2,
                status="ACTIVE",
                medication_name_ciphertext=current.medication_name_ciphertext,
                decision="PENDING",
                recorded_by_user_id=current.recorded_by_user_id,
                recorded_at=current.recorded_at,
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()


def test_concurrent_decisions_keep_one_active_revision(
    postgres_app: FastAPI,
    postgres_session_factory: sessionmaker[Session],
) -> None:
    doctor_id = _doctor(postgres_session_factory)
    with (
        TestClient(postgres_app, base_url="https://testserver", client=LOCAL_CLIENT) as first,
        TestClient(postgres_app, base_url="https://testserver", client=LOCAL_CLIENT) as second,
    ):
        first_csrf, second_csrf = _login(first), _login(second)
        appointment_id = _colon_with_checklist(first, first_csrf)
        added = first.post(
            _medication_url(appointment_id, "/items"),
            headers=_headers(first_csrf),
            json={"medication_name": "합성 경합약"},
        )
        item_key = added.json()["items"][0]["item_key"]
        url = _medication_url(appointment_id, f"/items/{item_key}/decision")

        def decide(client: TestClient, csrf_token: str, days: int):
            return lambda: client.post(
                url,
                headers=_headers(csrf_token),
                json={
                    "expected_revision": 1,
                    "decision": "HOLD",
                    "hold_days": days,
                    "physician_profile_id": doctor_id,
                    "physician_confirmed": True,
                },
            )

        statuses = _race(decide(first, first_csrf, 3), decide(second, second_csrf, 5))

    assert sorted(statuses) == [200, 409]
    with postgres_session_factory() as db:
        rows = db.execute(
            text("SELECT status, decision FROM medication_items ORDER BY revision")
        ).all()
    assert [(row.status, row.decision) for row in rows] == [
        ("SUPERSEDED", "PENDING"),
        ("ACTIVE", "HOLD"),
    ]


def test_upgrade_grants_medication_permissions_to_existing_roles(
    postgres_session_factory: sessionmaker[Session],
) -> None:
    """이미 Role이 Seed된 Database에도 0009 Migration이 복용약 권한을 부여한다."""

    query = text(
        "SELECT r.code AS role, p.code AS permission FROM iam.role_permissions rp "
        "JOIN iam.roles r ON r.id = rp.role_id "
        "JOIN iam.permissions p ON p.id = rp.permission_id "
        "WHERE p.code LIKE 'medication.%' ORDER BY r.code, p.code"
    )
    _alembic("downgrade", "20260922_0008")
    with postgres_session_factory() as db:
        assert db.execute(query).all() == []
    _alembic("upgrade", "head")
    with postgres_session_factory() as db:
        granted = {(row.role, row.permission) for row in db.execute(query)}
    assert granted == {
        (role, permission)
        for role in ("ADMIN", "ENDOSCOPY_STAFF", "FRONT_DESK")
        for permission in ("medication.decision", "medication.read", "medication.write")
    }


def test_d1_concurrent_attempts_and_encrypted_memo(postgres_app: FastAPI, postgres_session_factory: sessionmaker[Session]) -> None:
    """실제 행 잠금으로 중복 기록을 막고 pgcrypto 암호문·재조회·시각을 확인한다."""
    postgres_app.state.settings.d1_policy = "CALENDAR_DAY"
    with (
        TestClient(postgres_app, base_url="https://testserver", client=LOCAL_CLIENT) as first,
        TestClient(postgres_app, base_url="https://testserver", client=LOCAL_CLIENT) as second,
    ):
        first_csrf, second_csrf = _login(first), _login(second)
        patient_id = _create_patient(first, first_csrf)
        booking = first.post("/api/appointments", headers=_headers(first_csrf), json=_booking(patient_id, "09:00", UPPER))
        assert booking.status_code == 201, booking.text
        path = f"/api/appointments/{booking.json()['id']}/d1"
        # 둘 다 생성해도 유효한 업무는 하나만 남는다.
        assert _race(
            lambda: first.post(f"{path}/task", headers=_headers(first_csrf)),
            lambda: second.post(f"{path}/task", headers=_headers(second_csrf)),
        ) == (200, 200)
        task = first.get(path).json()["current"]
        user_id = first.get("/api/auth/me").json()["user"]["id"]
        attempt_at = datetime.now(UTC) - timedelta(minutes=1)
        recall_at = datetime.now(UTC) + timedelta(hours=1)
        payload = {
            "task_id": task["id"], "version": task["version"], "expected_fingerprint": task["write_fingerprint"],
            "contact": "UNREACHABLE", "intent": "UNKNOWN", "state": "RECONTACT_REQUIRED",
            "assignee_user_id": user_id, "attempted_at": attempt_at.isoformat(),
            "recall_at": recall_at.isoformat(), "memo": "Synthetic D1 encrypted memo",
        }
        results = _race(
            lambda: first.post(f"{path}/attempts", headers=_headers(first_csrf), json=payload),
            lambda: second.post(f"{path}/attempts", headers=_headers(second_csrf), json=payload),
        )
        assert sorted(results) == [200, 409]
        stored = second.get(path).json()
        assert stored["state"] == "RECONTACT_REQUIRED"
        record = stored["current"]["attempts"][0]
        assert record["memo"] == payload["memo"]
        assert datetime.fromisoformat(record["attempted_at"]) == attempt_at
        assert datetime.fromisoformat(record["recall_at"]) == recall_at
        assert stored["appointment"]["workflow_state"] == "BOOKED"
        assert stored["appointment"]["row_version"] == booking.json()["row_version"]
    with postgres_session_factory() as db:
        ciphertext = db.scalar(text("SELECT memo_ciphertext FROM d1_attempts"))
        assert b"Synthetic D1 encrypted memo" not in bytes(ciphertext)
        assert db.scalar(text("SELECT count(*) FROM d1_tasks WHERE ended_at IS NULL")) == 1
        assert db.scalar(text("SELECT count(*) FROM d1_attempts")) == 1


def test_upgrade_grants_d1_permissions_to_existing_roles(postgres_session_factory: sessionmaker[Session]) -> None:
    query = text("SELECT r.code AS role, p.code AS permission FROM iam.role_permissions rp JOIN iam.roles r ON r.id = rp.role_id JOIN iam.permissions p ON p.id = rp.permission_id WHERE p.code IN ('d1.read','d1.write')")
    _alembic("downgrade", "20261002_0011")
    with postgres_session_factory() as db:
        assert db.execute(query).all() == []
    _alembic("upgrade", "head")
    with postgres_session_factory() as db:
        assert {(row.role, row.permission) for row in db.execute(query)} == {
            ("ADMIN", "d1.read"), ("ADMIN", "d1.write"),
            ("FRONT_DESK", "d1.read"), ("FRONT_DESK", "d1.write"),
            ("ENDOSCOPY_STAFF", "d1.read"),
        }


def test_procedure_execution_is_unique_and_encrypts_notes(
    postgres_app: FastAPI, postgres_session_factory: sessionmaker[Session]
) -> None:
    from app.cli.seed_appointments import seed_synthetic_appointments
    from app.cli.seed_patients import seed_synthetic_patients
    from app.core.clock import today_in_seoul
    from app.models import Appointment

    today = today_in_seoul()
    day = today - timedelta(days=today.weekday() + 7)
    with postgres_session_factory() as db:
        seed_synthetic_patients(db, postgres_app.state.settings)
        assert seed_synthetic_appointments(db, start_date=day, end_date=day).created == 3
        booking = next(a for a in db.scalars(select(Appointment)).all() if len(a.procedures) == 2)
        path = f"/api/appointments/{booking.id}/execution"
        payload = {
            "row_version": booking.row_version,
            "started_at": f"{day}T10:32:00+09:00",
            "ended_at": f"{day}T10:40:00+09:00",
            "upper_outcome": "COMPLETED", "colon_outcome": "ABORTED",
            "interruption_reason": "Synthetic stop reason",
            "memo": "Synthetic execution memo",
        }
        db.commit()
    with (
        TestClient(postgres_app, base_url="https://testserver", client=LOCAL_CLIENT) as first,
        TestClient(postgres_app, base_url="https://testserver", client=LOCAL_CLIENT) as second,
    ):
        first_csrf, second_csrf = _login(first), _login(second)
        assert sorted(_race(
            lambda: first.post(path, headers=_headers(first_csrf), json=payload),
            lambda: second.post(path, headers=_headers(second_csrf), json=payload),
        )) == [201, 409]
        result = first.get(path).json()
        assert result["status"] == "PARTIAL"
        assert result["memo"] == payload["memo"]
        assert result["interruption_reason"] == payload["interruption_reason"]
    with postgres_session_factory() as db:
        row = db.execute(text(
            "SELECT memo_ciphertext, interruption_reason_ciphertext "
            "FROM procedure_executions"
        )).one()
        assert b"Synthetic execution memo" not in bytes(row.memo_ciphertext)
        assert b"Synthetic stop reason" not in bytes(row.interruption_reason_ciphertext)
