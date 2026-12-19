# Clinic Endoscopy Operations System

원내 내부망에서 사용하는 내시경 예약 → 준비 → D-1 확인 → 실제 검사 시행까지를 맡는
운영 시스템입니다. 조직검체·병리 Follow-up·Overdue와 검체 통계는 CoriOps Nexus가
맡습니다([DEC-34](./docs/02-product-requirements-document.md#92-2026-07-30-승인된-핵심-decision)).
EMR 또는 PACS를 대체하지 않으며, 현재 구현 범위는
**Phase 4 · Sprint 4C(검사 준비 완료 Gate) + Sprint 5A(D-1 수기 확인) + Sprint 6A(검사 시행 결과)**까지입니다. 환자 기능과
예약 조회·등록·변경·취소·No-show·이력, 14:00 오후 예외 확인, 날짜별 일정 예외 관리,
예약별 인적사항 1·2차 확인·정정·자동 무효화, 대장내시경 복용약 확인과 약별 의사
중단·지속 결정, 이중확인·약제 확인 없이는 막히는 검사 준비 완료가 Frontend까지 실제 API에
연결되어 있습니다. D-1 연락·금식·장정결·약제·내원시간 확인도 예약 상세와 확인 업무의
미완료 Risk Dashboard에서 실제 Backend에 기록합니다. 장정결제 Master·결제·PACS 확인·
통계는 이후 Sprint 범위라 아직 합성 Fixture나 저장하지 않는 Prototype으로
동작합니다.

> 실제 환자정보를 입력하지 마세요. Patient 기능은 구현했지만 개발 PC의 Disk
> 암호화와 실제 원내 PC 운영 Gate가 끝나지 않았습니다. Test·Seed는 합성
> 환자정보만 사용합니다.

## 현재 구현 상태

### Sprint 1 완료

- React·TypeScript Frontend와 기존 Queue-First Workbench Prototype
- FastAPI Modular Monolith
- PostgreSQL 16.14과 `iam` Schema
- Alembic 초기 Migration
- 사용자, 직원 Profile, 역할, Permission, Server-side Session
- Argon2id Password Hash
- HttpOnly Cookie, CSRF, Idle·Absolute Session 만료
- 로그인 실패 누적·계정 잠금
- 최초 로그인 임시 Password 강제 변경
- Backend Permission 단위 RBAC
- 최초 Role·Permission·관리자 Seed
- Caddy 내부 HTTPS와 내부망 Subnet 제한
- Docker Compose 기반 `postgres → migrate → backend → caddy` 기동 순서

### Sprint 2 완료

- Patient 등록·검색·상세 조회·정보 정정
- 차트번호 정규화와 Database Unique 중복 차단
- 이름·생년월일·성별 중복 후보 경고
- 검진 연도나이와 일반 만나이 계산 Domain Service
- 나이 비저장, 화면의 나이 옆 `남/여` 표시
- 연락처·특이사항 PostgreSQL `pgcrypto` 암호화 저장
- 변경 전후 값·사유·사용자를 보존하는 Patient History
- 물리 삭제 대신 비활성화·재활성화
- Backend `patient.read/create/update` Permission 검사
- 실제 API 기반 환자 검색·등록·정정 Frontend
- 합성 환자 Seed Script

### Sprint 3A Backend Core 완료

- 단일 내시경 일정 Resource
- 실제 Patient와 연결되는 Appointment·Procedure 저장
- 위 30분, 대장·동시 60분 점유시간 계산
- 월·화·목·금 09:00~12:00, 위 5건·대장 3건 Capacity
- 수·토 09:00~11:00 운영시간
- 일요일, 30분 Grid 밖, 운영 종료 초과 예약 차단
- Backend 시간충돌 재검증과 PostgreSQL Exclusion Constraint
- PostgreSQL 날짜별 Advisory Transaction Lock
- 예약 생성 History와 Schedule Policy Version 보존
- 가능 Slot, 예약 등록·기간조회·상세조회 API
- 3A 이후 추가: 위·대장 동시검사 `세트60`(60분)·`세트90`(90분) 선택
- Prototype 화면: 월간·주간·일간 기간별 이동, 주간·월간·연간 통계(수면/비수면 분리)

### Sprint 3B 1단계 Backend 완료

- 날짜별 휴진·운영시간·수용량·14:00 오후 예외 허용 Rule의 등록·승인·취소와 대체 이력
- 승인 시 새 규칙과 어긋난 기존 예약 목록 반환(자동 취소·이동 없음)
- 예약 변경을 같은 예약의 Revision으로 기록(`row_version` 동시 수정 차단)
- 예약 취소·No-show 기록과 Slot·Capacity 즉시 해제
- 14:00 오후 예외 등록(사유 필수)과 등록자가 아닌 직원의 확인
- 예약별 생성·변경·취소·No-show·확인 History API
- 실제 PostgreSQL에서 Migration, 동시 예약, UTC Session Timezone 통합 Test

### Sprint 3B 2단계 Frontend 연결 완료

실제 API에 연결된 화면:

- 로그인 권한에 따른 메뉴, 월간·주간·일간 일정 보드
- 예약 가능 시간 조회와 예약 등록(`409 TIME_CONFLICT` 시 가능 Slot 재조회)
- 당일 위내시경 등록과 관리자가 승인하는 30분 당일 연장 슬롯
- 날짜별 휴진·운영시간·수용량·오후 예외 허용 규칙(`day-policies`)을 일정 보드와
  예약 Form의 판정 기준으로 사용
- 실제 예약의 변경(날짜·시각·검사·수면·세트·진료 구분, 사유 필수), 취소, 시작
  이후 No-show 기록, 예약별 이력 조회. `row_version`으로 동시 수정을 막는다.
- 14:00 오후 예외 확인(등록자가 아닌 직원)
- 관리자 화면의 날짜별 일정 예외 등록·승인·취소와 영향받는 예약 안내

Sprint 3B는 2026-09-22 종료 검증(`verify.ps1`, `e2e.ps1`, 일회용 PostgreSQL 전용
Test)을 통과해 종료했습니다.

### Sprint 4A 인적사항 1·2차 확인 완료

- 예약별 1차·2차 확인과 확인 당시 Snapshot(이름·차트번호·생년월일·성별, 검사일·
  시각·검사·수면·세트·일반/검진, 계산된 나이·계산방식·기준일, 확인자·시각·방법·
  메모)을 PostgreSQL에 저장합니다. 원본이 바뀌어도 과거 Snapshot은 바뀌지 않습니다.
- 2차 확인은 유효한 1차 뒤, 1차 확인자와 다른 활성 계정만 할 수 있습니다. 관리자도
  같은 계정으로는 2차 확인할 수 없습니다.
- 2차 확인 정정은 사유가 필수이며, 원래 기록을 남기고 1차는 유지한 채 2차만 다시
  받습니다.
- 환자 이름·차트번호·생년월일·성별이나 예약 검사일·시각·검사 종류·수면·세트·
  일반/검진이 바뀌면 같은 Transaction에서 1·2차 확인을 무효화합니다. 연락처·
  특이사항·메모 변경은 확인을 유지합니다. 취소·No-show 예약은 새로 확인하지 않습니다.
- 예약 상세의 확인 Panel, `확인 업무` 화면의 이중확인 대기 목록(오늘부터 14일),
  주간 보드 왼쪽 업무 Queue가 실제 확인 상태를 보여 줍니다.
- 권한: `verification.primary`(관리자·원무)를 새로 만들고 기존 Database 역할에도
  Migration으로 부여합니다. 2차는 기존 `verification.secondary`(관리자·내시경 담당)를
  씁니다.

### Sprint 4B 대장내시경 복용약 확인·의사 결정 완료

- 예약별 복용약 확인: 전체 복용약 목록 확인과 '복용약 없음' 확인을 구별하고, 복용 분류
  (항응고제·항혈소판제·혈액순환제·심장약·신경계 약·만성질환 약), 수술·심혈관 시술 이력,
  EMR 기록을 저장합니다. 저장할 때마다 전체 값을 Revision으로 남깁니다.
- 약별 의사 결정: 중단(1~90일) 또는 복용 지속(사유 필수)을 결정 의사 Profile과 입력한
  로그인 사용자와 함께 기록합니다. 시스템은 중단 여부나 기간을 정하거나 권하지 않습니다.
  결정은 고치지 않고 새 Revision으로 쌓으며, 철회도 사유와 함께 남깁니다.
- 검사일이 바뀌면 기존 결정은 남기고 '재검토 필요'로 표시합니다. 새 결정은 의사가 다시
  정해야 하며, 지난 결정으로는 환자 안내·실제 중단 확인을 받지 않습니다.
- 환자 안내와 실제 중단 확인을 현재 결정에 기록합니다.
- 약 이름·복용약 목록·수술력·사유는 `pgcrypto`로 암호화합니다.
- 예약 상세 준비·약제 탭, 예약 등록 5단계, 주간 카드·일간 보드·업무 Queue·확인 업무
  화면이 실제 복용약 상태를 씁니다. 관리자 화면에서 의사 Profile을 관리합니다.
- 권한: `medication.read`·`medication.write`·`medication.decision`(관리자·원무·내시경 담당).
  기존 Database 역할에도 Migration으로 부여합니다.

### Sprint 4C 검사 준비 완료 Gate 완료

- 유효한 인적사항 1·2차 확인과 약제 확인 완료 없이 준비 완료를 기록하면
  `409 PREPARATION_INCOMPLETE`로 막습니다. 중단 결정 약은 환자 안내와 **실제 중단 확인**까지
  끝나야 약제 확인 완료(`COMPLETE`)입니다. 그전 상태는 `실제 중단 확인 필요`입니다.
- 준비 완료 뒤 예약·환자 핵심정보 변경, 2차 확인 정정, 복용약 기록 변경이 있으면 기록을
  지우지 않고 무효로 돌려 `준비 보류`로 표시합니다. 다시 준비 완료하려면 사람이 다시 기록합니다.
- 준비 완료 취소는 사유를 남깁니다. 권한은 기존 `procedure.write`(관리자·내시경 담당)입니다.
- 예약 상세 준비·약제 탭에 Gate Panel, 주간 카드·일간 목록에 준비 상태를 표시합니다.
- 예약 등록 달력의 날짜별 가능 수를 예약 창(4개월) 전체 예약으로 계산하도록 고쳤습니다.
- 예약별 초음파(복부·갑상선·심장·경동맥)를 등록·변경 때 저장하고 이력에 남깁니다. 내시경
  시간·수용량에는 영향을 주지 않습니다. 예약 변경 Dialog는 검사·수면(위·대장 각각 수면/비수면)·
  진료 구분·초음파를 가로 선택 버튼으로 다룹니다.

### Sprint 5A D-1 수기 확인 연결

- `D1_POLICY`를 명시한 경우에만 `CALENDAR_DAY`(달력상 전날) 또는
  `PREVIOUS_OPERATION_DAY`(승인된 휴진과 기존 운영규칙의 직전 운영일)로 대상일을 계산합니다.
  DEC-02의 운영 정책은 미확정입니다. 기본값은 없으며 미설정 시 운영 준비 오류를 표시하고
  대상 생성·연락 기록을 차단합니다. 합성 E2E만 `CALENDAR_DAY`를 지정합니다.
- 설정 이후 API로 예약을 생성·변경하면 같은 Transaction에서 D-1 업무를 생성합니다.
  기존 예약은 Queue에서 미생성 대상도 표시하고, 상세의 `D-1 업무 생성`으로 생성합니다.
  예약·검사일당 업무 한 건, 예약당 유효 업무 하나를 DB 제약으로 보장합니다.
- 통화·문자 안내·연락 불가, 진행·변경·취소 요청, 금식·장정결(대장)·약제·내원시간,
  담당자·연락 시도시각·저장자·서버 확인시각·재연락 예정시각·메모를 시도별로 추기합니다.
  미완료 기록에는 활성 원무/관리자 담당자와 미래 재연락 시각이 필요합니다. 메모는 `pgcrypto`로
  암호화합니다. 문자·전화는 직원의 수기 결과이며 외부 연락은 수행하지 않습니다.
- Backend는 필수 확인 누락과 현재 복용약 확인 미완료를 `422 D1_CHECKLIST_INCOMPLETE`로
  막습니다. D-1 약제 확인은 의사 결정·실제 중단 확인을 대체하지 않으며 준비 완료 Gate도
  바꾸지 않습니다. D-1 상태 변경은 예약 상태·예약 `row_version`을 덮어쓰지 않습니다.
- 일정 변경은 이전 D-1 일정 Revision을 이력 종료합니다. 같은 검사일로 변경·복귀하면 기존
  업무를 재사용하면서 종료 이력과 이전 시도를 남깁니다. 환자 핵심정보·약제 변경 뒤 완료 기록은
  보존하되 `재확인 필요`로 표시합니다. 취소·No-show는 Queue에서 제외하고 이력은 유지합니다.
- 예약 상세 `D-1 확인` 탭과 확인 업무의 D-1 Risk Dashboard는 실제 API를 사용합니다.
  대상일까지 도래한 미완료·연락 불가·약제/장정결 미확인·변경/취소 요청과 재연락 경과를 표시하고,
  상세의 기존 예약 변경·취소 Workflow로 연결합니다. 선택 업무일 +42일의 미래 검사 한도와
  과거 미완료를 조회하며, 재연락 경과를 먼저 정렬합니다.
- 미결: DEC-02 운영 정책 선택, 대상 생성/마감 시각, 당일 예약 제외 여부, 대상일 전 수기 확인의
  제한, 문자 확인 증빙 기준, 임상 안내 시간·용량·중단 규칙, 기존 업무의 정책 변경/휴진 재산정.
  정기 생성 Job, 자동 연락·임상 판단, 전체 오늘/Risk Dashboard 통합은 구현하지 않았습니다.

상세 구현·검증 경계는 [Sprint 5A 보고서](./docs/16-sprint-5a-d1-confirmation-report.md)를 참고하세요.

아직 합성 Fixture나 저장하지 않는 Prototype으로 동작하는 화면:

- 오늘 화면(Dashboard), 통계, 조직검체
- 예약 상세의 장정결제·lab·CLO 항목과 결제 편집기(실제 예약에서는 막혀 있고 미연결
  안내가 붙음)
- PACS 수기확인은 아직 없어 실제 예약 화면에서 숨깁니다.

개발 품질 기준:

- `scripts/verify.ps1`이 Backend `ruff`·`mypy`·`pytest`와 Frontend `oxlint`·
  `tsc`(src·tests·e2e)·Test·Build를 함께 검사합니다.
- PostgreSQL 통합 Test는 Migration을 적용한 Schema와 ORM metadata의 차이, 동시
  예약, 단계별 유효 확인 유일성, 확인과 핵심정보 변경의 경합도 검사합니다.
- `scripts/e2e.ps1`이 일회용 PostgreSQL과 실제 Backend·Browser로 예약 변경·이력·
  취소, 일정 예외 승인·취소, 두 직원의 1·2차 확인·정정·재확인·무효화, 복용약 확인·
  의사 결정·안내·실제 중단 확인·검사일 변경 재검토, 준비 완료 기록·취소와 확인 전 차단,
  예약 등록 달력의 날짜별 가능 수, D-1 재연락·필수항목 누락 차단·완료·Risk 흐름을 확인합니다.

2026-10-14 검증: Backend 140개(일반 검증에서 PostgreSQL 전용 14개 별도 건너뜀),
PostgreSQL 전용 14개, Frontend 61개, 실제 Backend Browser E2E 9개 통과.

상세 결과는 [Sprint 3B 2단계 보고서](./docs/11-sprint-3b-stage2-frontend-api-report.md),
[Sprint 3B 종료 검증·Sprint 4A 보고서](./docs/12-sprint-4a-identity-verification-report.md),
[Sprint 4B 보고서](./docs/13-sprint-4b-medication-review-report.md),
[Sprint 4C 보고서](./docs/15-sprint-4c-preparation-gate-report.md)를 참고하세요.

## 전체 로드맵

| 단계 | 범위 | 상태 | 문서 |
|---|---|---|---|
| Phase 1 | 요구사항 기준선·PRD·Decision Log | 완료 | [01](./docs/01-requirements-baseline.md), [02](./docs/02-product-requirements-document.md) |
| Phase 2 | 아키텍처·Database·Scheduling Engine 설계 | 완료 | [03](./docs/03-system-architecture-database-scheduling.md) |
| Phase 3 | UI/UX Prototype 명세 | 완료 | [04](./docs/04-ui-ux-prototype-specification.md) |
| Sprint 1 | 인증·Session·CSRF·RBAC, PostgreSQL·Alembic, Caddy 내부 HTTPS, Docker Compose | 완료 | [05](./docs/05-sprint-1-implementation-report.md) |
| Sprint 2 | Patient 등록·검색·정정 History, 차트번호 중복, 나이 계산, 연락처 암호화 | 완료 | [06](./docs/06-sprint-2-entry-gate.md), [07](./docs/07-sprint-2-implementation-report.md) |
| Sprint 3A | 예약 Backend Core(점유시간·운영시간·Capacity·충돌 차단·API), 세트60/90 | 완료 | [08](./docs/08-sprint-3a-implementation-report.md) |
| Sprint 3B | 날짜별 Override, 14:00 오후 예외 승인, 예약 변경·취소·No-show·Revision, 일정·예약 Form 실제 API 전환, PostgreSQL 동시성 통합 Test | 완료 (2026-09-22 종료 검증) | [10](./docs/10-sprint-3b-stage1-backend-report.md), [11](./docs/11-sprint-3b-stage2-frontend-api-report.md), [12](./docs/12-sprint-4a-identity-verification-report.md) |
| **Sprint 4** | 1차·2차 이중확인, PACS 수기확인, 장정결·약제·추가검사 | **진행 중** (4A 1·2차 이중확인, 4B 복용약 확인·의사 결정, 4C 준비 완료 Gate 완료 · PACS 수기확인·장정결·추가검사·약제 Master 예정) | [12](./docs/12-sprint-4a-identity-verification-report.md), [13](./docs/13-sprint-4b-medication-review-report.md), [15](./docs/15-sprint-4c-preparation-gate-report.md) |
| Sprint 5 | 예약금(정책 Version·거래원장), 취소, No-show, D-1 연락 | 진행 중 (5A D-1 수기 확인 연결 · 예약금 예정) | [16](./docs/16-sprint-5a-d1-confirmation-report.md) |
| Sprint 6 | 실제 검사 시행 결과(6A). Biopsy·CLO 검사대장, 병리 Follow-up·Overdue, 검체 Risk Dashboard·통계는 **CoriOps Nexus로 이관**(DEC-34) | 6A 완료 · 나머지 이관 | [17](./docs/17-sprint-6a-procedure-execution.md), [DEC-34](./docs/02-product-requirements-document.md#92-2026-07-30-승인된-핵심-decision) |
| Sprint 7 | 영구 Audit Log, Backup·Restore·월간 Restore Test, Windows 운영 Script | 예정 | — |
| 운영 Gate | 실제 서버 PC 반복 시험, 고정 IP·Hostname, 원내 PC HTTPS, 재부팅 자동기동, 디스크 암호화 | 예정 | [06](./docs/06-sprint-2-entry-gate.md) |

실제 환자정보는 Sprint 7과 운영 Gate가 모두 끝난 뒤에만 입력합니다. Design QA
기록은 [docs/qa](./docs/qa/)에 날짜·주제별로 보관합니다.

## 오랜만에 다시 시작할 때

### macOS(맥북)에서 작업할 때

Windows 전용 `.ps1`·`.cmd` 대신 같은 동작의 `scripts/*.sh`를 씁니다. 처음 준비, 자주 쓰는
명령, 지금 상태와 다음 작업, 결정 대기 항목은
[macOS 개발 안내](./docs/14-macos-development-guide.md)에 모아 두었습니다.

```bash
scripts/verify.sh
```

- `scripts/pg-test.sh`: 일회용 PostgreSQL Container에서만 PostgreSQL 전용 Test 실행
- `scripts/e2e.sh`: 일회용 Database·실제 Backend·Chrome으로 Browser E2E 실행

GitHub Actions의 **Verify Endoscopy OS**는 `main` 대상 PR과 `main` 업데이트에서 위
세 검증을 실행합니다. PR의 **Checks** 탭에서 결과를 확인할 수 있습니다.
PostgreSQL과 브라우저 테스트는 매번 별도의 일회용 DB와 합성 데이터만 사용합니다.
운영 비밀값·DB·배포에는 연결하지 않습니다.
- `scripts/dev.sh`: `.env` 없이 합성 데이터 미리보기 실행(http://127.0.0.1:5176)

같은 Script는 Windows Git Bash에서도 동작합니다.

### 원클릭 실행

Repository Root의 `Start-EndoscopyOS.cmd`를 Double-click하면 다음 작업을 자동으로
수행합니다.

1. Docker Engine 상태 확인
2. 필요하면 Docker Desktop 시작 후 준비 대기
3. `.env` 또는 합성 Preview 설정 선택
4. Image Build와 Container 기동
5. HTTPS 응답 확인
6. 기본 Browser에서 Application 열기

바탕화면 실행 아이콘이 필요하면 `Install-Desktop-Shortcut.cmd`를 최초 한 번만
실행합니다. 이후 바탕화면의 `내시경 운영 시스템`을 Double-click하면 됩니다.

종료는 `Stop-EndoscopyOS.cmd`를 사용합니다. 이 명령은 Container만 중지하며
Database Volume을 삭제하지 않습니다. 내부 CA Root 인증서 신뢰 등록은 보안상
자동화하지 않으므로 PC마다 최초 한 번만 별도로 수행합니다.

### 1. 코드만 빠르게 검증

Repository Root에서 다음 순서로 실행합니다.

한 번에 확인하려면 다음 명령만 실행하면 됩니다.

```powershell
.\scripts\verify.ps1
```

개별 명령은 다음과 같습니다.

```powershell
Push-Location backend
.\.venv\Scripts\ruff.exe check app tests
.\.venv\Scripts\mypy.exe
.\.venv\Scripts\pytest.exe -q
.\.venv\Scripts\python.exe -m pip check
Pop-Location

Push-Location frontend
npm run lint
npm run typecheck
npm run build
Pop-Location
```

실제 PostgreSQL·Backend·Browser로 예약 변경·이력·취소, 일정 예외, 두 직원의
인적사항 1·2차 확인, 복용약 확인·의사 결정 흐름을 확인하는 Smoke Test는 Docker가
필요해 `verify.ps1`과 따로 실행합니다. 매번 일회용 Database Container를 만들고 끝나면
지우며, 합성 계정(관리자·내시경 담당)·합성 의사 Profile과 환자만 씁니다. Browser는 설치된 Google Chrome을
씁니다(`E2E_BROWSER_CHANNEL`로 변경 가능).

```powershell
.\scripts\e2e.ps1
```

`backend\.venv` 또는 `frontend\node_modules`가 없다면 아래의 개발·Test 절에
있는 최초 설치 명령부터 실행합니다. Test와 Seed에는 합성 데이터만 사용합니다.

### 2. Docker Application 다시 실행

Root의 `.env`가 이미 구성되어 있을 때 실행합니다.

```powershell
docker compose config --quiet
docker compose up -d --build
docker compose ps
```

정상 상태는 `postgres`, `backend`, `caddy`가 `healthy`이고 `migrate`가
정상 종료된 상태입니다. Browser에서는 `.env`의 `CLINIC_HOSTNAME`에 설정한
내부 HTTPS 주소로 접속합니다.

종료와 재시작은 다음 명령을 사용합니다.

```powershell
docker compose stop
docker compose start
docker compose ps
```

운영 데이터가 있는 환경에서는 Volume을 삭제하는 `docker compose down -v`를
사용하지 마세요.

## Architecture

```mermaid
flowchart LR
    Staff["원내 직원 PC<br/>Chrome / Edge"]
    Caddy["Caddy<br/>내부 HTTPS :443"]
    React["React 정적 Build"]
    API["FastAPI<br/>내부 :8000"]
    DB["PostgreSQL 16<br/>내부 :5432"]

    Staff -->|"원내 LAN HTTPS"| Caddy
    Caddy --> React
    Caddy -->|"/api/*"| API
    API --> DB
```

Host에 공개되는 Port는 Caddy의 HTTPS 하나뿐입니다. FastAPI와 PostgreSQL
Port는 Docker 내부 Network에서만 사용합니다.

## 주요 Directory

```text
endoscopy-os/
├─ frontend/                  React·TypeScript UI
├─ backend/                   FastAPI·SQLAlchemy·인증·RBAC
├─ migrations/                Alembic Migration
├─ deployment/
│  ├─ caddy/                  내부 HTTPS와 보안 Header
│  ├─ postgres/               DB 계정·권한 초기화
│  └─ certificates/           공개 Root 인증서 보관 위치
├─ docker-compose.yml
├─ .env.example
└─ docs/
```

## Windows Docker 방식 실행

### 1. 사전 준비

- Windows 11
- Docker Desktop 또는 Docker Compose 호환 Runtime
- 서버 PC의 고정 내부 IP 또는 DHCP Reservation
- 내부 Hostname과 실제 원내 Subnet
- 관리자 권한 PowerShell

Docker Desktop 설치 가능 여부와 재부팅 후 자동기동은 실제 서버 PC에서
별도로 시험해야 합니다.

### 2. 환경설정 파일 만들기

Repository Root에서 실행합니다.

```powershell
Copy-Item .env.example .env
notepad .env
```

`.env`의 다음 Placeholder를 모두 서로 다른 난수로 바꿉니다.

- `POSTGRES_ADMIN_PASSWORD`
- `POSTGRES_MIGRATION_PASSWORD`
- `POSTGRES_APP_PASSWORD`
- `SESSION_SECRET`
- `FIELD_ENCRYPTION_KEY`

PowerShell에서 48-byte 난수를 만드는 예입니다.

```powershell
$bytes = New-Object byte[] 48
[Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
[Convert]::ToBase64String($bytes)
```

명령을 각 Secret마다 다시 실행해야 합니다. `.env`는 Git에 포함되지 않습니다.

다음 값도 실제 원내 환경으로 변경합니다.

- `CLINIC_HOSTNAME`
- `CLINIC_SITE_ADDRESS`
- `CLINIC_ALLOWED_HOSTS`
- `CLINIC_ALLOWED_ORIGINS`
- `CLINIC_ALLOWED_SUBNETS`
- `CADDY_ALLOWED_SUBNETS`

Backend 목록은 쉼표, Caddy 목록은 공백으로 구분합니다.

### 3. 구성 확인과 기동

```powershell
docker compose config --quiet
docker compose build
docker compose up -d
docker compose ps
```

기동 순서는 다음과 같습니다.

1. PostgreSQL Healthcheck
2. Alembic `upgrade head`
3. FastAPI Healthcheck
4. Frontend Artifact 복사
5. Caddy HTTPS 시작

상태 확인 시 `postgres`, `backend`, `caddy`가 `healthy`여야 합니다.

### 4. 최초 관리자 생성

관리자 Password를 `.env`에 장기 보관하지 않기 위해 현재 PowerShell Process에만
잠시 설정합니다.

```powershell
$env:BOOTSTRAP_ADMIN_LOGIN_ID = "clinic.admin"
$env:BOOTSTRAP_ADMIN_DISPLAY_NAME = "관리자"

$securePassword = Read-Host "최초 관리자 Password" -AsSecureString
$passwordPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($securePassword)

try {
    $env:BOOTSTRAP_ADMIN_PASSWORD = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($passwordPointer)
    docker compose --profile tools run --rm seed-identity
}
finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($passwordPointer)
    Remove-Item Env:BOOTSTRAP_ADMIN_PASSWORD -ErrorAction SilentlyContinue
    Remove-Item Env:BOOTSTRAP_ADMIN_LOGIN_ID -ErrorAction SilentlyContinue
    Remove-Item Env:BOOTSTRAP_ADMIN_DISPLAY_NAME -ErrorAction SilentlyContinue
}
```

- Password는 12~128자여야 합니다.
- 명령은 Password 원문을 출력하지 않습니다.
- 이미 활성 관리자 계정이 있으면 추가 관리자를 자동 생성하지 않습니다.
- 최초 로그인 직후 임시 Password를 변경해야 업무 화면에 들어갈 수 있습니다.
- 추가 사용자는 관리자 로그인 후 User API를 통해 등록합니다.
- 복용약 의사 결정을 기록하려면 관리자 화면의 `의사 Profile`에서 원장 Profile을 한 명
  등록합니다. 원장 1인 운영이라 의사 선택 항목을 두지 않으므로 활성 의사 Profile은 한 명만
  둡니다.

개발용 합성 환자 네 명이 필요할 때만 다음 명령을 실행합니다. 운영 환자
초기입력 용도로 사용하지 않습니다.

```powershell
docker compose --profile tools run --rm seed-patients
```

주간표 테스트용 합성 예약은 합성 환자를 확인한 뒤 2026-09-01부터
2026-09-19까지 생성합니다. 같은 명령을 다시 실행해도 동일 환자·날짜·시각의
예약은 중복 생성하지 않으며, 기존 예약과 충돌하는 Seed는 덮어쓰지 않고
건너뜁니다.

```powershell
docker compose --profile tools run --rm seed-appointments
```

기본 범위가 아닌 최대 31일의 테스트 구간은 Backend 컨테이너에서
`python -m app.cli.seed_appointments --start-date YYYY-MM-DD --end-date YYYY-MM-DD`
형식으로 지정할 수 있습니다. 운영 환자나 운영 예약 초기입력에는 사용하지
않습니다.

### 5. 내부 CA 공개 인증서 배포

Caddy 최초 기동 후 공개 Root 인증서를 복사합니다.

```powershell
docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt `
  .\deployment\certificates\clinic-endoscopy-root.crt
```

승인된 직원 PC의 `Local Computer > Trusted Root Certification Authorities`에
공개 Root 인증서만 설치합니다. Caddy CA Private Key가 저장된 Docker Volume은
복사하거나 공유하면 안 됩니다.

### 6. 접속

내부 DNS 또는 직원 PC의 `hosts` 설정이 끝나면 다음 주소로 접속합니다.

```text
https://<CLINIC_HOSTNAME>
```

Browser에 인증서 경고가 없어야 실제 환자정보 운영 Gate를 통과한 것입니다.

### 7. 중지와 상태 확인

```powershell
docker compose ps
docker compose logs --tail 100 backend
docker compose stop
docker compose start
```

운영 데이터가 있는 환경에서 `docker compose down -v`를 실행하면 Database
Volume을 삭제할 수 있으므로 사용하지 않습니다.

## 개발·Test

### Backend

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt

Push-Location backend
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
Pop-Location
```

Test는 합성 계정과 Memory Database만 사용합니다.

### Frontend

```powershell
Push-Location frontend
npm ci
npm run typecheck
npm test
npm run build
Pop-Location
```

Vite 개발 서버는 `/api`를 기본적으로 `http://127.0.0.1:8000`으로
Proxy합니다. 개발용 HTTP에서는 Backend의 Cookie 이름과 Secure 설정을
개발 환경으로 명시적으로 변경해야 하며, 운영은 반드시 Caddy HTTPS를 사용합니다.

### Alembic

운영 Migration은 Docker Compose의 `migrate` Service가 자동 수행합니다.
필요할 때 같은 운영 설정으로 Migration만 다시 실행하려면 Repository Root에서
다음 명령을 사용합니다.

```powershell
docker compose run --rm migrate
```

Local Python으로 Alembic을 직접 실행하려면 `DATABASE_URL` 또는
`POSTGRES_USER`·`POSTGRES_PASSWORD`를 별도로 설정해야 합니다. Runtime 계정이
아닌 Migration 전용 계정을 사용하십시오.

## API

| Method | Endpoint | 설명 |
|---|---|---|
| `POST` | `/api/auth/login` | 로그인과 Session·CSRF 발급 |
| `GET` | `/api/auth/me` | Session 확인과 CSRF Rotation |
| `POST` | `/api/auth/logout` | 현재 Session 폐기 |
| `POST` | `/api/auth/change-password` | Password 변경 |
| `GET` | `/api/users` | 사용자 목록 |
| `POST` | `/api/users` | 사용자 생성 |
| `GET` | `/api/users/roles` | 역할과 Permission 조회 |
| `GET` | `/api/users/permissions` | Permission 조회 |
| `PUT` | `/api/users/{id}/roles` | 역할 교체 |
| `PATCH` | `/api/users/{id}/activation` | 계정 활성화·비활성화 |
| `POST` | `/api/users/{id}/unlock` | 로그인 실패로 잠긴 계정 해제 |
| `GET` | `/api/patients` | 이름·차트번호·생년월일·성별 검색 |
| `POST` | `/api/patients` | 환자 등록 |
| `GET` | `/api/patients/chart-number-availability` | 차트번호 중복 사전 확인 |
| `GET` | `/api/patients/{id}` | 연락처·특이사항 포함 상세 조회 |
| `PATCH` | `/api/patients/{id}` | 사유를 포함한 환자정보 정정 |
| `GET` | `/api/patients/{id}/history` | 변경이력 조회 |
| `GET` | `/api/patients/{id}/age` | 기준일·방식별 나이 계산 |
| `PATCH` | `/api/patients/{id}/activation` | 비활성화·재활성화 |
| `GET` | `/api/appointments/availability` | 날짜별 규칙을 반영한 오전·오후 예외 가능 Slot 조회 |
| `GET` | `/api/appointments` | 기간별 실제 예약 조회(이중확인 상태 포함, 월간 6주 Grid까지 최대 42일) |
| `POST` | `/api/appointments` | 오전·14:00 오후 예외·당일 연장 슬롯 예약 생성(지난 날짜 차단) |
| `GET` | `/api/appointments/{id}` | 예약 상세 조회 |
| `GET` | `/api/appointments/{id}/history` | 예약 생성·변경·취소·No-show·확인 이력 |
| `PATCH` | `/api/appointments/{id}` | 사유와 `row_version`을 포함한 일정 변경(Revision) |
| `PATCH` 참고 | `additional_exams` | 생성·변경 요청에 초음파 코드 목록(`ABDOMINAL_US`·`THYROID_US`·`CARDIAC_US`·`CAROTID_US`). 변경에서 빼면 유지, 빈 목록이면 모두 제외 |
| `POST` | `/api/appointments/{id}/cancel` | 사유를 남기고 예약 취소 |
| `POST` | `/api/appointments/{id}/no-show` | 시작시각 이후 No-show 기록 |
| `POST` | `/api/appointments/{id}/confirm-exception` | 등록자가 아닌 직원의 오후 예외 확인 |
| `GET` | `/api/appointments/{id}/verifications` | 인적사항 확인 상태, 확인할 핵심정보와 지문, 유효한 1·2차와 전체 이력 |
| `POST` | `/api/appointments/{id}/verifications/primary` | 화면에 보인 핵심정보로 1차 확인(`verification.primary`) |
| `POST` | `/api/appointments/{id}/verifications/secondary` | 1차 확인자와 다른 직원의 2차 확인(`verification.secondary`) |
| `POST` | `/api/appointments/{id}/verifications/secondary/correct` | 사유를 남기고 완료된 2차 확인을 정정 |
| `GET` | `/api/appointments/{id}/medication-review` | 복용약 확인 상태, Checklist, 현재 의사 결정, 전체 이력, 활성 의사 Profile |
| `PUT` | `/api/appointments/{id}/medication-review/checklist` | `row_version`을 포함한 복용약 확인 저장 |
| `POST` | `/api/appointments/{id}/medication-review/items` | 중단 검토 약 추가(의사 결정 동시 기록은 `medication.decision` 필요) |
| `POST` | `/api/appointments/{id}/medication-review/items/{item_key}/decision` | 의사 중단·지속 결정을 새 Revision으로 기록 |
| `POST` | `/api/appointments/{id}/medication-review/items/{item_key}/withdraw` | 사유를 남기고 중단 검토 약 철회 |
| `POST` | `/api/appointments/{id}/medication-review/items/{item_key}/notify` | 현재 결정의 환자 안내 기록 |
| `POST` | `/api/appointments/{id}/medication-review/items/{item_key}/hold-confirmation` | 실제 중단 확인일 기록 |
| `GET` | `/api/appointments/{id}/preparation` | 준비 상태, Gate 항목별 통과 여부, 현재 준비 완료와 이력 |
| `POST` | `/api/appointments/{id}/preparation/ready` | Gate를 다시 판정한 뒤 준비 완료 기록(`procedure.write`) |
| `POST` | `/api/appointments/{id}/preparation/withdraw` | 사유를 남기고 준비 완료 취소(`procedure.write`) |
| `GET` | `/api/d1/queue?work_date=YYYY-MM-DD` | D-1 대상·과거 미완료와 재연락/약제 Risk(`d1.read`) |
| `GET` | `/api/appointments/{id}/d1` | 현재 D-1 상태·담당자 후보·전체 업무/연락 이력(`d1.read`) |
| `POST` | `/api/appointments/{id}/d1/task` | 정책에 따라 기존 예약의 업무를 중복 없이 생성(`d1.write`) |
| `POST` | `/api/appointments/{id}/d1/attempts` | 업무 버전·현재 정보 지문을 검증한 후 연락·준비 확인 추기(`d1.write`) |
| `GET` | `/api/staff-profiles/physicians` | 활성 의사 Profile(`medication.read`) |
| `GET`·`POST` | `/api/staff-profiles` | 직원·의사 명부 조회·등록(`identity.manage`) |
| `PATCH` | `/api/staff-profiles/{id}/activation` | 명부 비활성화·다시 활성화 |
| `GET` | `/api/schedule/day-policies` | 날짜별 휴진·운영시간·수용량·오후 예외 허용 조회 |
| `GET` | `/api/schedule/overrides` | 기간별 일정 예외 Rule 조회 |
| `POST` | `/api/schedule/overrides` | 일정 예외 Rule 등록(승인 대기) |
| `POST` | `/api/schedule/overrides/{id}/approve` | 승인과 영향받는 기존 예약 목록 반환 |
| `POST` | `/api/schedule/overrides/{id}/revoke` | 사유를 남기고 Rule 취소 |
| `GET` | `/api/schedule/additional-slots` | 날짜별 승인된 당일 연장 슬롯 조회 |
| `POST` | `/api/schedule/additional-slots` | 오전 일반 Slot이 모두 찬 당일에 30분 연장 슬롯 승인 |
| `POST` | `/api/schedule/additional-slots/{id}/revoke` | 사유를 남기고 연장 슬롯 취소(예약이 연결된 슬롯은 먼저 예약 취소) |
| `GET` | `/health/live` | Process 상태 |
| `GET` | `/health/ready` | Database 포함 준비 상태 |

사용자 관리 API는 `identity.manage` Permission이 필요합니다. 상태 변경 API는
Session Cookie와 함께 `Origin`, `X-CSRF-Token`을 검증합니다.
환자 목록은 연락처·특이사항을 반환하지 않으며 상세 Endpoint에서만 복호화합니다.

## Security 주의사항

- Browser LocalStorage·SessionStorage에 Session·환자정보를 저장하지 않습니다.
- Password, Session Token, CSRF Token 원문은 Database와 Log에 저장하지 않습니다.
- 연락처·특이사항은 `FIELD_ENCRYPTION_KEY`로 암호화하며 이 Key를 잃으면
  복호화할 수 없습니다. Database Backup과 분리해 안전하게 보관해야 합니다.
- 일반 Access Log는 운영 Container에서 비활성화합니다.
- 외부 Port Forwarding, DMZ, UPnP 공개를 사용하지 않습니다.
- 실제 운영 전 Windows Firewall에서 승인된 Subnet의 TCP 443만 허용합니다.
- Caddy와 Backend Subnet 제한은 Windows Docker Desktop NAT 환경에서
  실장비 검증이 필요합니다.

## 알려진 제한사항

- 개발 PC에서 PostgreSQL·Migration·Backend·Caddy 실제 기동, HTTPS 로그인,
  최초 Password 변경, RBAC, Container 재생성 후 데이터 유지까지 통과했습니다.
- 실제 접수실 Main PC의 재부팅 후 자동기동과 다른 원내 PC 접속시험은 아직
  수행하지 않았습니다.
- 개발 PC의 Disk 암호화가 꺼져 있으므로 실제 환자정보를 입력하면 안 됩니다.
- 로그인 실패는 계정 단위 잠금과 Client IP별 제한을 함께 적용합니다. IP별
  실패 기록은 Backend Process Memory에만 있어 재시작 시 초기화됩니다.
- 사용자·역할 변경의 영구 Audit Log는 Sprint 7 범위입니다. 인적사항 확인·정정·
  무효화 기록은 업무 이력이며 영구 Audit Log가 아닙니다.
- PACS 수기확인, 장정결제·추가 검사 등 준비 Checklist, 약제 Master(참고 중단기간)는 아직
  없습니다(Sprint 4 후속). 준비 완료 Gate는 이중확인과 약제 확인만 봅니다. 복용 분류로 의사 검토 대상을
  자동 판정하지 않으며, 예약 등록의 복용약 저장은 예약 생성과 한 Transaction이 아닙니다.
- PostgreSQL 통합 Test는 `TEST_POSTGRES_URL`을 지정했을 때만 실행됩니다. 대상
  Schema를 초기화하므로 일회용 Test Database에만 연결하세요. `scripts/pg-test.sh`가
  일회용 Container를 만들어 실행하고 지웁니다.
- Docker Desktop 자동기동, 내부 DNS, Windows Firewall, Caddy Root 인증서
  배포는 실제 서버 PC에서 승인·시험해야 합니다.

상세 결과는 다음 문서를 참고하세요.

- [Sprint 1 구현 보고서](./docs/05-sprint-1-implementation-report.md)
- [Sprint 2 진입 Gate](./docs/06-sprint-2-entry-gate.md)
- [Sprint 2 구현 보고서](./docs/07-sprint-2-implementation-report.md)
- [Sprint 3A 구현 보고서](./docs/08-sprint-3a-implementation-report.md)
- [Sprint 3B 1단계 Backend 보고서](./docs/10-sprint-3b-stage1-backend-report.md)
- [Sprint 3B 2단계 Frontend 연결 보고서](./docs/11-sprint-3b-stage2-frontend-api-report.md)
- [Sprint 3B 종료 검증·Sprint 4A 인적사항 1·2차 확인 보고서](./docs/12-sprint-4a-identity-verification-report.md)
- [Sprint 4B 대장내시경 복용약 확인·의사 결정 보고서](./docs/13-sprint-4b-medication-review-report.md)
- [macOS 개발 안내·현재 상태·다음 작업](./docs/14-macos-development-guide.md)
- [Sprint 4C 검사 준비 완료 Gate 보고서](./docs/15-sprint-4c-preparation-gate-report.md)
- [Sprint 5A D-1 수기 확인 보고서](./docs/16-sprint-5a-d1-confirmation-report.md)
- [병리 PDF Import 보안 설계안 (Sprint 6 참고)](./docs/09-pathology-pdf-import-security-design.md)
