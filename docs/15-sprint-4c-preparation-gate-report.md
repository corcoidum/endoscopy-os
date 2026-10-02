# Sprint 4C 검사 준비 완료 Gate 보고서

- 작업일: 2026-10-01
- 데이터: 합성 환자·합성 직원 계정·합성 약 이름만 사용
- 요구사항: PRD PRO-002(준비 Gate), VER-004(핵심변경 무효화·준비 Gate), MED-005(실제 확인),
  상태 전이표의 `IN_PROGRESS → READY`, `READY → ON_HOLD`
- 결정: 중단 결정 약은 **실제 중단 확인까지** 끝나야 준비 완료할 수 있다(2026-10-01 사용자 결정).
- 범위 밖: PACS 수기확인(DEC-31 미정), 장정결제·추가 검사 등 준비 Checklist, 내원·검사 시작
  기록, Git push·외부 배포·운영 Database 변경
- 관련 QA 기록: [2026-10-02 검사 준비 완료 Gate QA](./qa/2026-10-02-preparation-gate.md)
- 함께 고친 결함: 예약 등록 달력의 날짜별 `가능 N`(커밋 `93201b9`, 6장)

## 1. 이번 단계로 고른 이유

Sprint 4A·4B로 이중확인과 복용약 확인이 실제 기록이 됐지만, 그 결과로 검사를 막는 규칙이
없었다. PRD는 "유효한 핵심 확인과 필수 약제 Review 없이 준비완료를 차단"하고 "API 직접호출로
Gate를 우회할 수 없어야" 한다고 정한다. 남은 Sprint 4 항목 중 결정이 끝나 바로 만들 수 있는 것이
이 Gate였다.

## 2. 구현 범위

### Backend

**약제 상태 추가** — `medication_state`에 `HOLD_CONFIRMATION_REQUIRED`(실제 중단 확인 필요)를
더했다. 순서는 `NOTIFICATION_REQUIRED` 다음이며, 중단(`HOLD`) 결정 약에 실제 중단 확인일이
없으면 `COMPLETE`가 되지 않는다. 지속(`CONTINUE`) 결정 약은 환자 안내까지만 본다.

**저장 구조** — Migration `20261001_0010`

| Table | 내용 |
|---|---|
| `appointment_preparations` | 준비 완료 기록. 기록자·시각, 그때의 핵심정보 지문(`core_fingerprint`), Gate 항목별 상태(`gate_snapshot`), 무효화 시각·사용자·종류·사유 |

- 행은 지우지 않는다. 무효가 되면 `is_valid=false`와 무효화 정보를 남긴다.
- 유효한 준비 완료는 예약마다 하나뿐이다(부분 Unique Index `uq_appointment_preparations_valid`).
- CHECK 제약: 무효 행은 무효화 시각·사용자·종류·사유 필수, 유효 행에는 무효화 정보 금지.

**Gate** — `app/services/preparations.py`

| 항목 | 통과 조건 |
|---|---|
| 인적사항 1·2차 확인 | `verification_state = VERIFIED` |
| 약제 확인 | `medication_state`가 `NOT_REQUIRED` 또는 `COMPLETE`(중단 약은 실제 중단 확인까지) |
| 예약 상태 | `BOOKED`(취소·No-show는 `409 APPOINTMENT_NOT_ACTIVE`) |

- 빠진 항목이 있으면 `409 PREPARATION_INCOMPLETE`. 메시지에 빠진 항목과 현재 상태를 적는다.
  예: `준비 완료 전에 끝내야 할 항목이 있습니다: 약제 확인(실제 중단 확인 필요)`.
- 쓰기는 이중확인과 같은 순서(환자 → 예약)로 행을 잠그고 Gate를 다시 판정한다.

**준비 상태** — 예약 목록·상세 응답에 `preparation_state`를 더했다.

| 상태 | 뜻 |
|---|---|
| `NOT_READY` | 준비 완료 기록이 없거나, 직원이 사유를 남기고 취소했다 |
| `READY` | 유효한 기록이 있고, 지금 지문과 Gate가 모두 맞는다 |
| `ON_HOLD` | 준비 완료 뒤 핵심정보·이중확인·약제 기록이 바뀌어 다시 확인해야 한다 |

**자동 무효화(READY → ON_HOLD)**

| 계기 | 무효화 종류 |
|---|---|
| 예약 핵심정보(검사일·시작시각·검사·수면·세트·일반/검진) 변경 | `CORE_CHANGED` |
| 환자 핵심정보(이름·차트번호·생년월일·성별) 변경 | `CORE_CHANGED` |
| 2차 확인 정정 | `VERIFICATION_CHANGED` |
| 복용약 확인 저장, 중단 검토 약 추가·철회, 의사 결정 재기록 | `MEDICATION_CHANGED` |
| 직원의 준비 완료 취소(사유 필수) | `WITHDRAWN` → `NOT_READY` |

- 무효화는 변경과 같은 Transaction이라 변경이 실패하면 함께 되돌아간다.
- 유효 기록이 남아 있어도 지금 지문이나 Gate가 맞지 않으면 `READY`로 보지 않는다(방어선 2중).
- 다시 Gate를 통과해도 자동으로 `READY`가 되지 않는다. 사람이 다시 기록해야 한다.

**API**

| Method | Endpoint | 권한 | 설명 |
|---|---|---|---|
| `GET` | `/api/appointments/{id}/preparation` | `appointment.read` | 상태, Gate 항목, `can_mark_ready`, 현재 기록, 전체 이력 |
| `POST` | `/api/appointments/{id}/preparation/ready` | `procedure.write` | Gate를 다시 판정한 뒤 준비 완료 기록 |
| `POST` | `/api/appointments/{id}/preparation/withdraw` | `procedure.write` | 사유를 남기고 준비 완료 취소 |

- 권한은 새로 만들지 않고 이미 있는 `procedure.write`(관리자·내시경 담당)를 썼다. PRO-002의
  담당(내시경, 관리자)과 같다. 그래서 역할 Migration이 없다.

### Frontend

- 예약 상세 `준비·약제` 탭 맨 위에 준비 완료 Panel: 상태, Gate 항목별 통과 여부, `준비 완료 기록`
  (Gate 미충족이면 비활성), `준비 완료 취소`(사유 필수), 준비 보류 사유 안내, 이력.
- `업무 요약` 탭에 `검사 준비` 한 줄 상태.
- 주간 카드에 `준비완료`·`준비보류` 표시, 일간 목록 이름 옆에 준비 상태.
- 약제 상태 표시에 `실제 중단 확인 필요`를 더했다(확인 업무 Queue 순서도 안내 다음).
- 이중확인·약제·준비 상태가 바뀌면 Panel이 Gate를 다시 받는다.

## 3. 실행한 검사

| 검사 | 결과 |
|---|---|
| `scripts/verify.sh` | 통과 |
| Backend `ruff`·`mypy` | 통과 |
| Backend `pytest` | 125 통과, PostgreSQL 전용 12 건너뜀(`TEST_POSTGRES_URL` 없음) |
| Frontend `oxlint`·`tsc`(src·tests·e2e)·Test·Build | 통과, Test 52개 |

새 Backend Test(`tests/test_preparations_api.py`, 10개): Gate 차단과 빠진 항목 메시지, 안내 뒤
실제 중단 확인 전 차단, 위내시경만 있는 예약, 중복 준비 완료 차단, 예약·환자 핵심정보 변경,
2차 확인 정정, 복용약 변경 뒤 보류와 재기록, 사유 필수 취소, 권한·CSRF·취소 예약, 부분 Unique
Index, 역할 정의. 기존 복용약 Test 2개는 새 규칙(안내 뒤 `HOLD_CONFIRMATION_REQUIRED`)에 맞췄다.

새 Frontend Test(`tests/preparations-api.test.ts`, 3개)와 예약 응답 Mapping Test를 더했다.

## 4. Docker 복구 뒤 실행한 검사(2026-10-02)

2026-10-01에는 Docker Desktop이 시작할 때 `%LOCALAPPDATA%\Docker\run\sailor-ingest.sock`을 열지
못해 멈춰 아래 검사를 미뤘다. 2026-10-02 Docker를 다시 실행한 뒤 모두 돌렸다.

| 검사 | 결과 |
|---|---|
| `scripts/pg-test.sh` | PostgreSQL 전용 12개 통과(Migration `20261001_0010`, Schema·ORM 비교 포함) |
| `scripts/e2e.sh` | 7개 통과(새 `booking-calendar`, `preparation` 2개, 바꾼 `medication-review` 포함) |
| 화면 확인 | Gate 차단·준비 완료·핵심정보 변경 뒤 준비 보류 3가지 통과 |

QA 기록: [2026-10-02 검사 준비 완료 Gate QA](./qa/2026-10-02-preparation-gate.md)

## 5. 남은 제한

- PACS 확인(DEC-31)과 장정결제·추가 검사 등 준비 Checklist는 Gate에 없다.
- 준비 완료는 검사일과 관계없이 기록할 수 있다. 당일만 허용할지는 정하지 않았다.
- 취소·No-show로 바뀐 예약의 준비 완료 기록은 무효로 돌리지 않는다. 화면과 Gate는 `BOOKED`가
  아니면 준비 완료를 받지 않는다.
- 내원·검사 시작·완료 상태(`IN_PROGRESS`·검사 시작 Gate)는 아직 없다.
- 준비 완료 기록은 업무 이력이며 변경 불가 영구 Audit Log가 아니다(Sprint 7).

## 6. 실행 환경 문제와 제품 결함

| 구분 | 내용 |
|---|---|
| 실행 환경 문제 | 2026-10-01 Docker Desktop 시작 실패(4장). 제품 코드와 무관하며 2026-10-02 Docker 재실행으로 풀렸다. |
| 제품 결함(수정) | 예약 등록 달력의 날짜별 `가능 N`이 주간 보드가 불러온 예약만으로 계산됐다. 이제 오늘부터 4개월 예약을 API 한도 단위로 받아 세고, 받는 중에는 `확인 중`, 실패하면 숨긴다. |
| 제품 결함(수정) | 중단 결정 약을 환자에게 안내만 하면 실제 중단 확인 전에도 `약제 확인 완료`로 보였다. 이제 `실제 중단 확인 필요`로 남는다. |
