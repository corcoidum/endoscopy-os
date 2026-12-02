import { useEffect, useState, type FormEvent } from "react";
import { ApiError } from "./api";
import {
  procedureExecutionsApi,
  type BowelPreparation,
  executionStatusLabels,
  type Outcome,
  type ProcedureExecution,
} from "./procedureExecutionsApi";

const outcomeLabels: Record<Outcome, string> = {
  COMPLETED: "완료",
  ABORTED: "중단",
  NOT_PERFORMED: "미시행",
};
const bowelLabels: Record<BowelPreparation, string> = {
  ADEQUATE: "적절",
  INADEQUATE: "불충분",
  NOT_ASSESSED: "평가 안 함",
};
const seoulTime = new Intl.DateTimeFormat("ko-KR", {
  dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Seoul",
});

type RecordState =
  | { state: "loading" }
  | { state: "error"; message: string }
  | { state: "loaded"; record: ProcedureExecution | null };

type Props = {
  appointmentId: string;
  rowVersion: number | undefined;
  active: boolean;
  plannedUpper: boolean;
  plannedColon: boolean;
  canWrite: boolean;
  csrfToken: string | null;
  onRecorded: () => void;
};

export function AppointmentExecutionPanel({
  appointmentId, rowVersion, active, plannedUpper, plannedColon, canWrite, csrfToken, onRecorded,
}: Props) {
  const [result, setResult] = useState<RecordState>({ state: "loading" });
  const [reload, setReload] = useState(0);
  const [upper, setUpper] = useState<Outcome | "">("");
  const [colon, setColon] = useState<Outcome | "">("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [bowel, setBowel] = useState<BowelPreparation | "">("");
  const [reason, setReason] = useState("");
  const [memo, setMemo] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const aborted = (plannedUpper && upper === "ABORTED") || (plannedColon && colon === "ABORTED");
  const colonStarted = plannedColon && (colon === "ABORTED" || colon === "COMPLETED");

  useEffect(() => {
    let current = true;
    procedureExecutionsApi.get(appointmentId).then(
      (record) => { if (current) setResult({ state: "loaded", record }); },
      (err: unknown) => {
        if (current) {
          setResult({ state: "error", message: err instanceof Error ? err.message : "결과 조회에 실패했습니다." });
        }
      },
    );
    return () => { current = false; };
  }, [appointmentId, reload]);

  function retryRead() {
    setResult({ state: "loading" });
    setReload((value) => value + 1);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || !canWrite || !active || !csrfToken || rowVersion === undefined
        || result.state !== "loaded" || result.record) return;
    setError("");
    setBusy(true);
    try {
      const record = await procedureExecutionsApi.save(appointmentId, {
        row_version: rowVersion,
        upper_outcome: plannedUpper ? upper || null : null,
        colon_outcome: plannedColon ? colon || null : null,
        started_at: `${start}:00+09:00`,
        ended_at: `${end}:00+09:00`,
        bowel_preparation: colonStarted ? bowel || null : null,
        interruption_reason: aborted ? reason.trim() : null,
        memo: memo.trim() || null,
      }, csrfToken);
      setResult({ state: "loaded", record });
      onRecorded();
    } catch (err) {
      setError(err instanceof Error ? err.message : "검사 결과 저장에 실패했습니다.");
      if (err instanceof ApiError && err.code === "PROCEDURE_ALREADY_RECORDED") {
        retryRead();
      }
    } finally {
      setBusy(false);
    }
  }

  function outcomeSelect(label: string, value: Outcome | "", setValue: (value: Outcome | "") => void) {
    return <label>{label}
      <select value={value} onChange={(event) => setValue(event.target.value as Outcome | "")} required>
        <option value="">상태 선택</option>
        {Object.entries(outcomeLabels).map(([code, text]) => <option key={code} value={code}>{text}</option>)}
      </select>
    </label>;
  }

  const existing = result.state === "loaded" ? result.record : null;
  return <section className="appointment-detail-section" aria-label="실제 검사 결과">
    <h3>실제 검사 결과</h3>
    <p>예약 계획과 별개로 실제 시행 내역을 기록합니다.</p>
    {result.state === "loading" && <p role="status">검사 결과를 불러오는 중입니다.</p>}
    {result.state === "error" && <div role="alert">
      <p>{result.message}</p>
      <button type="button" onClick={retryRead}>다시 조회</button>
    </div>}
    {error && <p role="alert">{error}</p>}
    {existing && <dl className="appointment-detail-list appointment-execution-summary">
      <div><dt>검사 결과</dt><dd>{executionStatusLabels[existing.status]}</dd></div>
      {existing.upper_outcome && <div><dt>위내시경</dt><dd>{outcomeLabels[existing.upper_outcome]}</dd></div>}
      {existing.colon_outcome && <div><dt>대장내시경</dt><dd>{outcomeLabels[existing.colon_outcome]}</dd></div>}
      <div><dt>실제 시작</dt><dd>{seoulTime.format(new Date(existing.started_at))}</dd></div>
      <div><dt>실제 종료</dt><dd>{seoulTime.format(new Date(existing.ended_at))}</dd></div>
      <div><dt>기록자·시각</dt><dd>{existing.recorded_by_name} · {seoulTime.format(new Date(existing.recorded_at))}</dd></div>
      {existing.bowel_preparation && <div><dt>장정결 평가</dt><dd>{bowelLabels[existing.bowel_preparation]}</dd></div>}
      {existing.interruption_reason && <div className="appointment-execution-note"><dt>중단 사유</dt><dd>{existing.interruption_reason}</dd></div>}
      {existing.memo && <div className="appointment-execution-note"><dt>메모</dt><dd>{existing.memo}</dd></div>}
    </dl>}
    {result.state === "loaded" && !result.record && <>
      <p>아직 기록된 검사 결과가 없습니다.</p>
      {canWrite && active && csrfToken && rowVersion !== undefined && (plannedUpper || plannedColon) &&
        <form onSubmit={submit} className="form-grid">
          <fieldset disabled={busy} className="appointment-execution-fields">
            {plannedUpper && outcomeSelect("위내시경 시행 결과", upper, setUpper)}
            {plannedColon && outcomeSelect("대장내시경 시행 결과", colon, setColon)}
            <label>실제 시작 (한국 시간)<input type="datetime-local" value={start} onChange={(event) => setStart(event.target.value)} required /></label>
            <label>실제 종료 (한국 시간)<input type="datetime-local" value={end} onChange={(event) => setEnd(event.target.value)} required /></label>
            {colonStarted && <label>장정결 평가
              <select value={bowel} onChange={(event) => setBowel(event.target.value as BowelPreparation | "")}>
                <option value="">선택 안 함</option>
                {Object.entries(bowelLabels).map(([code, text]) => <option key={code} value={code}>{text}</option>)}
              </select>
            </label>}
            {aborted && <label>중단 사유<textarea value={reason} onChange={(event) => setReason(event.target.value)} maxLength={500} required /></label>}
            <label>메모 (선택)<textarea value={memo} onChange={(event) => setMemo(event.target.value)} maxLength={500} /></label>
            <small>저장한 결과를 이 화면에서 덮어쓰거나 삭제할 수 없습니다.</small>
            <button type="submit" className="primary-button">{busy ? "저장 중…" : "검사 결과 저장"}</button>
          </fieldset>
        </form>}
    </>}
  </section>;
}
