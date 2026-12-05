# Endoscopy OS · Codex 인계

- 확인일: 2026-12-05 (한국시간)
- 기능 기준: GitHub `main` 커밋 `82a42a8`. 이 인계 브랜치는 문서만 변경한다.
- 합성 데이터만 사용한다. 운영 DB, 실환자정보, 운영 환경값은 사용하지 않는다.

## 지금까지 완료된 것

- 예약, 본인 확인, 복용약 확인, 준비 완료, D-1 확인: 아래 10월 기록 참고.
- [PR #1](https://github.com/corcoidum/endoscopy-os/pull/1): PRO-003 실제 검사 시행 결과 기록이 병합됐다. [Sprint 6A 보고서](./17-sprint-6a-procedure-execution.md) 참고.
- [PR #2](https://github.com/corcoidum/endoscopy-os/pull/2): `main` 대상 PR과 `main` 푸시에서 단위·PostgreSQL·브라우저 검사를 자동 실행한다.

## 다음 작업: PRO-003 브라우저 실패 한 건 재현

[현재 main의 CI](https://github.com/corcoidum/endoscopy-os/actions/runs/46873595208)에서는 린트·타입·단위 테스트·빌드·PostgreSQL 검사가 통과했다. 브라우저는 9/10 통과했다. `frontend/e2e/procedure-execution.spec.ts`에서 위·대장 동시 예약에 위만 시행한 결과를 저장한 뒤 화면의 '부분 완료' 표시를 찾지 못했다. 저장 실패, 조회·표시 문제, 테스트 타이밍 중 어느 쪽인지는 미확정이다.

1. 새 작업 브랜치에서 합성 예약으로 해당 테스트를 재현한다. Playwright trace와 저장 응답, 다시 조회한 결과를 비교한다.
2. 원인만 고친 별도 PR을 열고 PR 및 병합 후 `main`의 전체 CI 통과를 확인한다.
3. 그다음 PRO-004 검체 연계를 검토한다. 병리 대장 관리 주체와 중복 전달 방지를 정하기 전에는 연계를 구현하지 않는다.

이 문서 작업에서 제품 코드는 바꾸지 않았고, 위 CI 결과는 기존 실행 기록이다.

## 참고: 2026-10-27 작업 재개 기록

아래는 10월 작업 메모의 보존본이다. 당시의 '현재'와 '다음'은 10월 기준이며 위 인계 내용이 우선한다.

### 프로젝트 재개 정리와 다음 작업

- 정리일: 2026-10-27
- 코드 기준: `main`, `7597b6881ee2f708bd00dd13b53a5a3d1a002650` (2026-10-14)
- 원격 확인: `git fetch origin --prune`, `git pull --ff-only origin main` 성공. 원격과 로컬 차이 0건.
- 이 문서는 현황과 다음 구현 계획이다. 아래의 다음 작업을 구현 완료한 보고서가 아니다.

### 1. 지금 어디까지 왔는가

요구사항·설계·화면 Prototype을 만든 뒤, 실제 Backend와 PostgreSQL에 업무를 차례로 연결했다.
현재는 **예약 → 인적사항 이중확인 → 복용약·의사 결정 → 준비 완료 Gate → D-1 수기 확인**까지
저장·조회한다. 내원·검사 시작·실제 검사 완료·병리 Follow-up까지 연결한 상태는 아니다.

Phase는 큰 설계/개발 구간이고 Sprint는 구현을 나눈 작업 단위다. Phase 1~3은 설계 단계,
Sprint 1 이후는 Phase 4 구현 단계다. 뒤 Sprint의 일부를 먼저 구현했으므로 번호만 보고 앞 단계가
전부 끝났다고 판단하지 않는다.

| 단계 | 목적과 실제 동작 | 현재 상태 |
|---|---|---|
| Phase 1~3 | 요구사항·Decision Log, 데이터·일정 설계, 화면 Prototype 명세 | 설계 완료 |
| Sprint 1 | 직원 로그인·Session·권한, FastAPI·PostgreSQL·React, 내부 HTTPS·Docker 기반 | 개발 구현 완료 |
| Sprint 2 | 환자 등록·검색·정정 이력, 차트번호 중복 차단, 나이 계산, 연락처 암호화 | 개발 구현 완료 |
| Sprint 3A | 예약 저장·조회, 검사별 점유시간, 운영시간·수용량·시간 충돌 차단 | 개발 구현 완료 |
| Sprint 3B | 휴진·일정 예외 승인, 예약 변경·취소·No-show·이력, 월간·주간·일간 화면 API 연결 | 종료 검증 완료(9월 22일) |
| Sprint 4A | 서로 다른 직원의 인적사항 1·2차 확인, 확인 당시 Snapshot·정정·변경 후 무효화 | 개발 구현 완료 |
| Sprint 4B | 대장내시경 복용약 확인, 약별 의사 중단/지속 결정·안내·실제 중단 확인 | 개발 구현 완료 |
| Sprint 4C | 이중확인·약제 확인이 끝나야 준비 완료 허용, 핵심 변경 후 준비 보류 | 개발 구현 완료 |
| Sprint 4 잔여 | PACS 수기확인, 장정결제·추가검사 확인, 약제 Master | 미구현·정책 확인 필요 |
| Sprint 5A | D-1 연락 결과·준비 확인·담당자·재연락·이력, 확인 업무의 D-1 Risk 목록 | 개발 구현 완료, 운영 정책 미확정 |
| Sprint 5 잔여 | 예약금 정책 Version·거래원장, 환불·취소 누적/제한 정책 | 미구현·정책 확인 필요 |
| Sprint 6 | 당일 검사 업무, 실제 검사 완료, Biopsy·CLO·병리 Follow-up, 통합 Risk·통계 | 예정. 일부 화면은 Prototype |
| Sprint 7 | 영구 Audit Log, Backup·Restore·복원시험, 운영 Script 완성 | 예정. 시작·중지 Script 등 일부 기반 존재 |
| 운영 Gate | 실장비·직원 PC·HTTPS·재부팅·디스크 암호화·복구 시험 | 미완료 |

Sprint 3B에서 예약 취소·No-show 기록은 구현했다. Sprint 5에 남은 것은 그 기록을 바탕으로 한
금전 처리와 누적 제한 정책이다. D-1의 장정결 확인 체크도 장정결제 Master·처방/복용 기록의
완성을 뜻하지 않는다. 초음파 선택 저장 역시 추가검사 수행 확인과는 다르다.

### 2. 실제 저장 기능과 Prototype 구분

| 실제 API·DB 연결 | 남은 Prototype/미구현 |
|---|---|
| 환자, 예약과 일정 예외, 예약 이력 | 오늘 Dashboard·통계·조직검체 |
| 인적사항 1·2차 확인, 복용약·의사 결정, 준비 완료 Gate | 장정결제 Master·lab·CLO 업무 기록·예약금 |
| 예약 상세 D-1 탭, 확인 업무의 D-1 Risk | PACS 수기확인, 실제 검사 시작/완료, 병리 통합 Risk |

코드 확인 근거:

- `frontend/src/App.tsx`: 일정 화면은 `backendAppointments`를 사용하지만 `TodayView`에는
  Prototype `appointments`와 `pathologyCases`를 전달한다.
- `frontend/src/ScheduleViews.tsx`: `TodayView`·`DashboardMetrics`는 `2026-07-30`을 사용하며,
  즉시 확인 건수 일부도 고정값이다.
- `frontend/src/appointmentsApi.ts`: 예약 응답에 `verification_state`, `medication_state`,
  `preparation_state`가 이미 있다. D-1 상태는 별도 `d1Api`에서 조회한다.

### 3. 다음 구현 권장: PRO-001 당일 검사 업무목록의 첫 연결

Sprint 6 전체를 시작하기보다, **오늘 화면에서 현재 예약과 준비 상태를 확인하고 기존 상세로
들어가는 조회 흐름**을 먼저 연결한다. 이미 있는 API를 재사용할 수 있고 새 임상·환불 정책을
정하지 않아도 된다. 이 작업을 끝내도 Sprint 4·5의 잔여 항목은 계속 남는다.

#### 첫 작업 범위

1. 서울 기준 오늘 날짜의 예약을 기존 예약 목록 API로 조회하고 시간순으로 표시한다.
2. 인적사항·위/대장·각 수면 여부, 이중확인·약제·준비 상태를 Backend 값으로 표시한다.
3. 실제 예약 상세를 열고 기존 확인·준비·변경 흐름으로 이어지게 한다. 저장 뒤 오늘 목록을 갱신한다.
4. 조회 중·조회 실패·빈 목록을 구별하고 재조회 경로를 제공한다.
5. 연결되지 않은 예약금·병리·PACS 건수는 실제 업무 지표처럼 표시하지 않는다.

조회 데이터 흐름:

```text
서울 기준 오늘
→ GET /api/appointments (해당 날짜)
→ BOOKED 예약·시간순 정렬
→ 인적사항·검사·이중확인·약제·준비 상태
→ 예약 상세
→ 기존 API로 직원 작업
→ 목록 재조회
```

후속 작업으로 D-1을 오늘 화면에 함께 표시한다. D-1 Queue는 업무일 기준이라 오늘 검사 전체의
상태 목록과 같지 않다. 예약 ID로 맞추되 Queue에 없다는 이유로 확인 완료로 추정하지 않는다.
`D1_POLICY` 미설정·권한 없음·부분 조회 실패를 구별하는 방식까지 설계하고 연결한다.

첫 작업은 PRO-001의 부분 구현이다. D-1 통합·PACS·담당자 등 전체 요구사항의 완료로 보고하지 않는다.
내원·검사 시작/완료 상태 전이와 준비 Gate 확장은 별도 작업으로 남긴다.

#### 수정 예상 파일

| 파일 | 변경 목적 |
|---|---|
| `frontend/src/App.tsx` | 오늘 화면에 실제 예약·조회 상태 전달, 상세 연결·저장 후 갱신 |
| `frontend/src/ScheduleViews.tsx` | 고정 날짜·건수 제거, 실제 당일 목록·상태 표시 |
| `frontend/src/calendarQueries.ts` | 오늘 조회 범위 확인·필요 시 최소 수정 |
| `frontend/src/appointmentPresentation.ts` | 기존 표시 함수를 우선 재사용 |
| `frontend/tests`, `frontend/e2e` | 날짜·건수·상세 연결·오류 복구 검증 |

화면 수정 전 `frontend/AGENTS.md`를 읽는다. 신규 production dependency나 Migration은 현재
첫 작업 계획에 필요하지 않다.

#### 완료 기준

- 합성 API 예약을 등록하면 당일 목록과 건수가 일치한다. 과거 고정 Fixture는 섞이지 않는다.
- 취소·No-show는 활성 검사 순서와 건수에서 제외한다.
- 준비 완료·보류와 이중확인·약제 상태가 상세/API와 일치한다. 조회 실패를 0건으로 표시하지 않는다.
- 조회 전용 사용자는 목록을 읽되 수정 권한을 얻지 않는다.
- 상세 저장 뒤 목록이 갱신되고, 재조회 시 열린 상세/입력 소실 여부도 확인한다.
- `scripts/verify.ps1`, `scripts/e2e.ps1`과 Browser 화면 확인을 실행하고 날짜별 QA를 남긴다.
- Backend·Migration·동시성을 바꾸면 `scripts/pg-test.sh`의 일회용 Container 검사도 실행한다.

### 4. 구현과 별개로 정할 운영 정책

| 우선순위 | 결정 | 영향을 받는 작업 |
|---|---|---|
| 먼저 | DEC-02: D-1을 달력상 전날/직전 운영일 중 무엇으로 할지 | D-1 운영. 현재 기본값 없고 미설정 시 기록 차단 |
| 준비 확장 전 | 장정결제·추가검사 확인을 준비 완료 필수로 할지, 당일만 완료 가능한지 | Sprint 4 후속 Gate |
| 검사 시작 전 | DEC-31: PACS 수기확인이 필수인지 | 검사 시작 상태·Gate |
| 예약금 전 | DEC-10: 환불정책, DEC-15: 취소·No-show 산정기간/제외사유 | Sprint 5 잔여 |
| 병리 전 | DEC-09: 단계별 Overdue 기한 | Sprint 6 병리 Follow-up |

이 정리는 위 정책을 승인하거나 설정을 바꾸지 않는다. 실제 환자정보 입력은 Sprint 7과 운영
Gate 완료 이후로 유지한다.

### 5. 검증 이력

- 기존 2026-10-14 기록: Backend 140개, PostgreSQL 전용 14개, Frontend 61개,
  실제 Backend Browser E2E 9개 통과. 상세는 [Sprint 5A 보고서](./16-sprint-5a-d1-confirmation-report.md).
- 2026-10-27 `scripts/verify.ps1` 통과: Backend ruff·mypy(72개 소스)·일반 Test·dependency 검사,
  Frontend lint·typecheck·61개 Test·Build·`dist/client/index.html` 확인.
- `TEST_POSTGRES_URL` 미설정을 확인했다. PostgreSQL 전용 14개는 이번 일반 검증에서 건너뛰었다.
  문서 정리만 수행해 PostgreSQL 통합 Test·Browser E2E·수동 화면 QA는 이번에 재실행하지 않았다.
- 환경: sandbox 실행은 pytest에서 진행 출력 없이 대기해 중단했다. 같은 Script를 승인된 실행
  환경에서 다시 실행해 통과했다. Backend Test에는 Starlette TestClient의 httpx deprecation
  경고가 있었으나 실패는 없었다. 제품 코드는 변경하지 않았다.
- 문서 상대 링크와 `git diff --check`를 확인했다. 변경은 README 안내와 이 재개 문서이며,
  커밋·push·배포·운영 Database 변경은 수행하지 않았다.
