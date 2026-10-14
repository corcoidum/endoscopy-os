import { useEffect, useState } from "react";
import { mapAppointmentResponse } from "./appointmentsApi";
import { formatSeoulDateTime } from "./appointmentPresentation";
import { seoulTodayIso } from "./calendarDates";
import type { Appointment } from "./data";
import { d1Api, D1_LABELS, d1PolicyLabel, type D1Queue } from "./d1Api";

export function D1QueuePanel({ revision, onOpen, onLoaded }: { revision: number; onOpen: (appointment: Appointment) => void; onLoaded: (appointments: Appointment[]) => void }) {
  const [workDate, setWorkDate] = useState(seoulTodayIso());
  const [result, setResult] = useState<{ key: string; data: D1Queue } | null>(null);
  const [error, setError] = useState("");
  const [incompleteOnly, setIncompleteOnly] = useState(true);
  const key = `${workDate}:${revision}`;
  useEffect(() => {
    let cancelled = false;
    void d1Api.queue(workDate).then((data) => {
      if (cancelled) return;
      setResult({ key, data }); setError("");
      onLoaded(data.items.map((item) => mapAppointmentResponse(item.appointment)));
    }).catch((cause: unknown) => { if (!cancelled) setError(cause instanceof Error ? cause.message : "D-1 목록 조회 실패"); });
    return () => { cancelled = true; };
  }, [workDate, key, onLoaded]);
  const data = result?.key === key ? result.data : null;
  const risks = data?.items.filter((item) => item.risk_reasons.length > 0) ?? [];
  const items = incompleteOnly ? risks : data?.items ?? [];
  return <section className="confirmation-section" aria-label="D-1 Risk Dashboard">
    <h2>D-1 검사 확인 · 미완료 Risk Dashboard</h2>
    <p className="field-note">선택 업무일까지 도래한 대상과 과거 미완료 예약입니다. 미래 검사 조회는 업무일 +42일까지입니다. 경과한 재연락을 먼저 표시합니다.</p>
    <div className="verification-queue-summary"><label>업무일<input type="date" required value={workDate} onChange={(event) => { if (event.target.value) { setWorkDate(event.target.value); setError(""); } }} /></label>
      <label><input type="checkbox" checked={incompleteOnly} onChange={(event) => setIncompleteOnly(event.target.checked)} />미완료만</label>
      <span>미완료 <strong>{data ? risks.length : "—"}</strong></span>
    </div>
    {error ? <p role="alert" className="schedule-action-dialog__error">{error}</p> : !data ? <p>조회 중입니다.</p> : data.warning ? <p role="alert" className="verification-alert">{data.warning}</p> : <>
      <p className="field-note">산정정책 · {d1PolicyLabel(data.policy)}</p>
      {items.length === 0 ? <p>표시할 D-1 업무가 없습니다.</p> : <div className="d1-risk-list" role="list" aria-label="D-1 업무 목록">{items.map((item) => {
        const latest = item.current?.attempts[0];
        return <button className="data-table__row" role="listitem" key={item.appointment.id} onClick={() => onOpen(mapAppointmentResponse(item.appointment))}>
          <span><strong>{item.appointment.patient_name}</strong><small>{item.appointment.chart_number}</small></span>
          <span>검사 {item.appointment.service_date} {item.appointment.start_time.slice(0, 5)}<small>대상일 {item.due_date} · 달력상 전날 {item.calendar_day_before}</small></span>
          <span>{D1_LABELS[item.state]}<small>{item.risk_reasons.join(" · ")}</small></span>
          <span>담당 {latest?.assignee_name ?? "미배정"}<small>재연락 {latest?.recall_at ? formatSeoulDateTime(latest.recall_at) : "미기록"}</small></span>
          <span>확인 열기</span>
        </button>;
      })}</div>}
    </>}
  </section>;
}
