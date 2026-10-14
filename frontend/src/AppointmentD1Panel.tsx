import { useEffect, useState } from "react";
import { ApiError } from "./api";
import { formatSeoulDateTime } from "./appointmentPresentation";
import { d1Api, D1_LABELS, d1PolicyLabel, d1SeoulTimestamp, type D1AttemptDraft, type D1Status } from "./d1Api";

export type D1Access = {
  csrfToken: string | null; canRead: boolean; canWrite: boolean; currentUserId: string;
  revision: number; onChanged: (message: string) => void;
};
const freshDraft = (userId: string): D1AttemptDraft => ({
  contact: "PHONE", intent: "UNKNOWN", state: "IN_PROGRESS", fasting_confirmed: false,
  bowel_prep_confirmed: false, medication_confirmed: false, arrival_confirmed: false,
  assignee_user_id: userId, attempted_at: "", recall_at: null, memo: "",
});
const contactLabels = { PHONE: "통화", SMS: "문자 안내", UNREACHABLE: "연락 불가" };
const intentLabels = { PROCEED: "검사 진행 확인", CHANGE: "변경 요청", CANCEL: "취소 요청", UNKNOWN: "미확인" };

export function AppointmentD1Panel({ appointmentId, access }: { appointmentId: string; access: D1Access }) {
  const [status, setStatus] = useState<D1Status | null>(null);
  const [draft, setDraft] = useState(() => freshDraft(access.currentUserId));
  const [attemptTime, setAttemptTime] = useState("");
  const [recallTime, setRecallTime] = useState("");
  const [pending, setPending] = useState(false);
  const [loadedKey, setLoadedKey] = useState("");
  const [failureKey, setFailureKey] = useState("");
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);
  const key = `${appointmentId}:${access.revision}:${reload}`;
  const loading = loadedKey !== key;
  const loadFailed = failureKey === key;
  useEffect(() => {
    if (!access.canRead) return;
    let cancelled = false;
    void d1Api.status(appointmentId).then((updated) => {
      if (!cancelled) { setStatus(updated); setError(""); setFailureKey(""); setLoadedKey(key); }
    }).catch((cause: unknown) => {
      if (!cancelled) { setFailureKey(key); setLoadedKey(key); setError(cause instanceof Error ? cause.message : "D-1 조회 실패"); }
    });
    return () => { cancelled = true; };
  }, [appointmentId, access.canRead, key]);
  if (!access.canRead) return <p className="field-note">D-1 연락 이력 조회 권한이 없습니다.</p>;
  const run = async (action: (csrf: string) => Promise<D1Status>, message: string) => {
    if (!access.csrfToken) return;
    setPending(true); setError("");
    try {
      const updated = await action(access.csrfToken);
      setStatus(updated);
      access.onChanged(message);
      return true;
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "D-1 저장 실패");
      if (cause instanceof ApiError && cause.code === "D1_STALE") setReload((value) => value + 1);
      return false;
    } finally { setPending(false); }
  };
  const patch = (value: Partial<D1AttemptDraft>) => setDraft((current) => ({ ...current, ...value }));
  const editable = status && status.appointment.workflow_state === "BOOKED" && status.policy && access.canWrite;
  const colon = status?.appointment.procedures.some((item) => item.procedure_code === "COLON");
  return <section className="verification-panel" aria-label="D-1 검사 확인">
    <div className="verification-panel__heading"><h3>D-1 검사 확인</h3>
      {status && <span className={`verification-state verification-state--${status.state === "COMPLETED" ? "success" : "warning"}`} aria-label="D-1 상태">{D1_LABELS[status.state]}</span>}
    </div>
    {loading && <p className="field-note">D-1 상태를 불러오는 중입니다.</p>}
    {status?.warning && <p className="verification-alert" role="alert">{status.warning}</p>}
    {status && <>
      <p className="field-note">업무 대상일 {status.due_date ?? "미정"} · 달력상 검사 전날 {status.calendar_day_before} · {d1PolicyLabel(status.current?.policy ?? status.policy)}</p>
      {status.risk_reasons.length > 0 && <p className="verification-alert">{status.risk_reasons.join(" · ")}</p>}
      <p className="field-note">예약 상태와 D-1은 별도 기록입니다. 문자 발송·전화 연결은 하지 않습니다. 변경·취소 요청은 업무 요약에서 별도로 처리해 주세요.</p>
      {status.current?.attempts[0] && <dl className="appointment-detail-list" aria-label="최근 D-1 기록">
        <div><dt>연락 결과</dt><dd>{contactLabels[status.current.attempts[0].contact]} · {intentLabels[status.current.attempts[0].intent]}</dd></div>
        <div><dt>담당자</dt><dd>{status.current.attempts[0].assignee_name}</dd></div>
        <div><dt>확인 시각</dt><dd>{status.current.attempts[0].confirmed_at ? formatSeoulDateTime(status.current.attempts[0].confirmed_at) : "미완료"}</dd></div>
        <div><dt>재연락 예정</dt><dd>{status.current.attempts[0].recall_at ? formatSeoulDateTime(status.current.attempts[0].recall_at) : "없음"}</dd></div>
        <div><dt>메모</dt><dd>{status.current.attempts[0].memo ?? "없음"}</dd></div>
      </dl>}
      {editable && !status.current && <button type="button" className="primary-button" disabled={pending || loading || loadFailed} onClick={() => void run((csrf) => d1Api.ensure(appointmentId, csrf), "D-1 업무를 생성했습니다.")}>D-1 업무 생성</button>}
      {editable && status.current && <form className="verification-correction d1-form" onSubmit={(event) => {
        event.preventDefault();
        const task = status.current;
        const attempted = d1SeoulTimestamp(attemptTime);
        if (!task || !attempted) return;
        void run((csrf) => d1Api.record(appointmentId, task, { ...draft, attempted_at: attempted, recall_at: d1SeoulTimestamp(recallTime) }, csrf), "D-1 연락·확인을 기록했습니다.").then((saved) => {
          if (saved) { setDraft(freshDraft(access.currentUserId)); setAttemptTime(""); setRecallTime(""); }
        });
      }}>
        <fieldset disabled={pending || loading || loadFailed}>
          <legend>새 연락·확인 기록</legend>
          <div className="d1-form-grid">
            <label>연락 결과<select value={draft.contact} onChange={(event) => patch({ contact: event.target.value as D1AttemptDraft["contact"], ...(event.target.value === "UNREACHABLE" ? { state: "RECONTACT_REQUIRED", intent: "UNKNOWN" } : {}) })}>{Object.entries(contactLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
            <label>환자 의사<select value={draft.intent} onChange={(event) => patch({ intent: event.target.value as D1AttemptDraft["intent"] })}>{Object.entries(intentLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
            <label>업무 상태<select value={draft.state} onChange={(event) => patch({ state: event.target.value as D1AttemptDraft["state"] })}><option value="IN_PROGRESS">확인 중</option><option value="RECONTACT_REQUIRED">재연락 필요</option><option value="COMPLETED">D-1 완료</option></select></label>
            <label>담당자<select required value={draft.assignee_user_id} onChange={(event) => patch({ assignee_user_id: event.target.value })}><option value="">선택</option>{status.assignees.map((user) => <option key={user.id} value={user.id}>{user.name}</option>)}</select></label>
            <label>연락 시도시각 (서울)<input required type="datetime-local" value={attemptTime} onChange={(event) => setAttemptTime(event.target.value)} /></label>
            <label>재연락 예정시각 (서울)<input required={draft.state !== "COMPLETED"} type="datetime-local" value={recallTime} onChange={(event) => setRecallTime(event.target.value)} /></label>
          </div>
          <div className="d1-checks">{([
            ["fasting_confirmed", "금식 확인"], ["bowel_prep_confirmed", "장정결 확인"],
            ["medication_confirmed", "약제 안내·복용 확인"], ["arrival_confirmed", "내원시간 재안내"],
          ] as const).filter(([key]) => key !== "bowel_prep_confirmed" || colon).map(([key, label]) => <label key={key}><input type="checkbox" checked={draft[key]} onChange={(event) => patch({ [key]: event.target.checked })} />{label}</label>)}</div>
          <p className="field-note">시간·용량·중단기간은 시스템이 정하지 않습니다. 승인된 안내를 직원이 확인한 사실만 기록합니다. 완료 시 저장된 약제 확인도 필요합니다.</p>
          <label>메모<textarea maxLength={1000} rows={2} value={draft.memo} onChange={(event) => patch({ memo: event.target.value })} /></label>
          <button type="submit" className="primary-button">연락·확인 기록 저장</button>
        </fieldset>
      </form>}
      <details className="verification-history"><summary>D-1 업무·시도 이력 {status.history.reduce((total, task) => total + task.attempts.length, 0)}건</summary>
        {status.history.map((task) => <div key={task.id}><strong>{task.service_date} 검사 · 대상일 {task.due_date}{task.ended_at ? ` · 종료 ${task.ended_reason} (${task.ended_by_name} · ${formatSeoulDateTime(task.ended_at)})` : " · 현재 업무"}</strong>
          {task.closures.map((entry, index) => <p className="field-note" key={index}>예약 Revision {entry.appointment_version} 종료 · {entry.reason} · {formatSeoulDateTime(entry.ended_at)}</p>)}
          <ol>{task.attempts.map((attempt) => <li key={attempt.id}>
            <strong>{contactLabels[attempt.contact]} · {intentLabels[attempt.intent]} · {D1_LABELS[attempt.state]}{attempt.appointment_version !== task.appointment_version ? " · 이전 일정 기록" : ""}</strong>
            <span>담당 {attempt.assignee_name} · 기록 {attempt.recorded_by_name} · 시도 {formatSeoulDateTime(attempt.attempted_at)} · 저장 {formatSeoulDateTime(attempt.recorded_at)}</span>
            <span>금식 {attempt.fasting_confirmed ? "확인" : "미확인"} · 장정결 {attempt.bowel_prep_confirmed ? "확인" : "미확인/대상 아님"} · 약제 {attempt.medication_confirmed ? "확인" : "미확인"} · 내원시간 {attempt.arrival_confirmed ? "확인" : "미확인"}</span>
            {attempt.confirmed_at && <span>확인 완료 {formatSeoulDateTime(attempt.confirmed_at)}</span>}
            {attempt.recall_at && <span>재연락 {formatSeoulDateTime(attempt.recall_at)}</span>}
            {attempt.memo && <small>{attempt.memo}</small>}
          </li>)}</ol>
        </div>)}
      </details>
    </>}
    {error && <p className="schedule-action-dialog__error" role="alert">{error}</p>}
    <button type="button" className="text-button" disabled={pending} onClick={() => { setError(""); setReload((value) => value + 1); }}>최신 D-1 상태 조회</button>
  </section>;
}
