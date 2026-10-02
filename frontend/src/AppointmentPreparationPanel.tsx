import { useEffect, useState } from "react";
import { formatSeoulDateTime } from "./appointmentPresentation";
import { Icon } from "./icons";
import {
  PREPARATION_INVALIDATION_LABELS,
  PREPARATION_STATE_LABELS,
  PREPARATION_STATE_TONES,
  preparationErrorMessage,
  preparationNeedsReload,
  preparationsApi,
  type PreparationRecord,
  type PreparationStatus,
} from "./preparationsApi";

type StatusResult = { key: string; status: PreparationStatus | null; error: string };

export type PreparationAccess = {
  csrfToken: string | null;
  canWrite: boolean;
  onChanged: (message: string) => void;
};

function RecordLine({ record }: { record: PreparationRecord }) {
  return (
    <span>
      {record.ready_by_name} · {formatSeoulDateTime(record.ready_at)}
    </span>
  );
}

/**
 * 검사 준비 완료 Gate. 이중확인과 약제 확인(중단 약은 실제 중단 확인까지)이 끝나야
 * 준비 완료를 기록할 수 있다. 판정은 Backend가 다시 하므로 화면 값은 안내용이다.
 */
export function AppointmentPreparationPanel({
  appointmentId,
  revision,
  access,
}: {
  appointmentId: string;
  /** 예약·이중확인·약제 상태가 바뀌면 달라지는 값. 바뀌면 Gate를 다시 받는다. */
  revision: string;
  access: PreparationAccess;
}) {
  const [reload, setReload] = useState(0);
  const [result, setResult] = useState<StatusResult | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [withdrawing, setWithdrawing] = useState(false);
  const [reason, setReason] = useState("");
  const key = `${appointmentId}:${revision}:${reload}`;

  useEffect(() => {
    let cancelled = false;
    void preparationsApi
      .status(appointmentId)
      .then((status) => {
        if (!cancelled) setResult({ key, status, error: "" });
      })
      .catch((cause: unknown) => {
        if (cancelled) return;
        setResult({ key, status: null, error: preparationErrorMessage(cause) });
      });
    return () => {
      cancelled = true;
    };
  }, [appointmentId, key]);

  // 다시 받는 동안에는 직전 상태를 그대로 보여 줘 펼친 이력·입력이 닫히지 않게 한다.
  const status = result?.key === key ? result.status : (result?.status ?? null);
  if (!status) {
    return (
      <section className="verification-panel" aria-label="검사 준비 완료">
        {result?.key === key && result.error ? (
          <p className="schedule-action-dialog__error" role="alert">
            {result.error}
          </p>
        ) : (
          <p className="field-note">준비 상태를 불러오는 중입니다.</p>
        )}
      </section>
    );
  }

  const active = status.workflow_state === "BOOKED";
  const canWrite = active && access.canWrite;
  const lastInvalidated = status.current ? null : status.history.find((item) => !item.is_valid);

  const run = async (action: (csrf: string) => Promise<PreparationStatus>, message: string) => {
    if (!access.csrfToken) {
      setError("보안 세션이 없어 저장할 수 없습니다. 다시 로그인해 주세요.");
      return false;
    }
    setPending(true);
    setError("");
    try {
      const updated = await action(access.csrfToken);
      setResult({ key, status: updated, error: "" });
      access.onChanged(message);
      return true;
    } catch (cause) {
      setError(preparationErrorMessage(cause));
      if (preparationNeedsReload(cause)) {
        setReload((current) => current + 1);
        access.onChanged("");
      }
      return false;
    } finally {
      setPending(false);
    }
  };

  return (
    <section className="verification-panel preparation-panel" aria-label="검사 준비 완료">
      <div className="verification-panel__heading">
        <div>
          <span className="eyebrow">검사 준비</span>
          <h3>준비 완료 Gate</h3>
        </div>
        <span
          className={`verification-state verification-state--${PREPARATION_STATE_TONES[status.state]}`}
          aria-label={`준비 상태 ${PREPARATION_STATE_LABELS[status.state]}`}
        >
          {PREPARATION_STATE_LABELS[status.state]}
        </span>
      </div>

      {status.state === "ON_HOLD" && lastInvalidated?.invalidation_type && (
        <div className="verification-alert" role="status">
          <Icon name="warning" />
          <div>
            <strong>
              준비 보류 · {PREPARATION_INVALIDATION_LABELS[lastInvalidated.invalidation_type]}
            </strong>
            <span>
              {lastInvalidated.invalidation_reason}
              {lastInvalidated.invalidated_at
                ? ` (${lastInvalidated.invalidated_by_name ?? "시스템"} · ${formatSeoulDateTime(lastInvalidated.invalidated_at)})`
                : ""}
              . 아래 항목을 다시 확인한 뒤 준비 완료를 새로 기록해 주세요.
            </span>
          </div>
        </div>
      )}

      <ul className="preparation-checks" aria-label="준비 완료 조건">
        {status.checks.map((check) => (
          <li key={check.code} className={check.satisfied ? "is-satisfied" : "is-missing"}>
            <Icon name={check.satisfied ? "check" : "warning"} />
            <strong>{check.label}</strong>
            <span>{check.detail}</span>
          </li>
        ))}
      </ul>
      <p className="field-note">
        PACS 확인과 장정결제 등 준비 Checklist는 아직 준비 완료 조건에 포함하지 않습니다.
      </p>

      {status.current && (
        <dl className="appointment-detail-list verification-stages" aria-label="유효한 준비 완료">
          <div>
            <dt>준비 완료</dt>
            <dd><RecordLine record={status.current} /></dd>
          </div>
        </dl>
      )}

      {!active && (
        <p className="field-note">취소되었거나 No-show로 기록된 예약은 준비 완료할 수 없습니다.</p>
      )}
      {active && !access.canWrite && status.state !== "READY" && (
        <p className="field-note">
          이 계정에는 준비 완료 권한이 없습니다. 내시경 담당이나 관리자에게 요청해 주세요.
        </p>
      )}
      {canWrite && status.state !== "READY" && (
        <button
          type="button"
          className="primary-button"
          disabled={pending || !status.can_mark_ready}
          title={status.can_mark_ready ? undefined : "위 조건을 모두 끝내면 준비 완료할 수 있습니다."}
          onClick={() =>
            void run(
              (csrf) => preparationsApi.markReady(appointmentId, csrf),
              "준비 완료를 기록했습니다.",
            )
          }
        >
          <Icon name="check" />
          준비 완료 기록
        </button>
      )}
      {canWrite && status.state === "READY" && !withdrawing && (
        <button
          type="button"
          className="secondary-button verification-correct-button"
          disabled={pending}
          onClick={() => {
            setError("");
            setWithdrawing(true);
          }}
        >
          <Icon name="history" />
          준비 완료 취소
        </button>
      )}

      {withdrawing && (
        <form
          className="verification-correction"
          onSubmit={(event) => {
            event.preventDefault();
            void run(
              (csrf) => preparationsApi.withdraw(appointmentId, reason.trim(), csrf),
              "준비 완료를 취소했습니다.",
            ).then((saved) => {
              if (!saved) return;
              setWithdrawing(false);
              setReason("");
            });
          }}
        >
          <div>
            <strong>준비 완료를 취소하시겠습니까?</strong>
            <span>기록은 지우지 않고 취소 사유와 시각을 남깁니다. 준비 전 상태로 돌아갑니다.</span>
          </div>
          <label>
            취소 사유
            <textarea
              autoFocus
              rows={2}
              maxLength={500}
              value={reason}
              disabled={pending}
              onChange={(event) => {
                setReason(event.target.value);
                setError("");
              }}
              placeholder="예: 다른 예약에 잘못 기록"
            />
          </label>
          <div>
            <button
              type="button"
              className="secondary-button"
              disabled={pending}
              onClick={() => {
                setWithdrawing(false);
                setReason("");
                setError("");
              }}
            >
              그대로 유지
            </button>
            <button type="submit" className="danger-button" disabled={pending || !reason.trim()}>
              준비 완료 취소
            </button>
          </div>
        </form>
      )}

      {error && (
        <p className="schedule-action-dialog__error" role="alert">
          {error}
        </p>
      )}

      {status.history.length > 0 && (
        <details className="verification-history">
          <summary>준비 완료 이력 {status.history.length}건</summary>
          <ol aria-label="준비 완료 이력">
            {status.history.map((record) => (
              <li key={record.id} className={record.is_valid ? "" : "is-invalid"}>
                <strong>준비 완료 · {record.is_valid ? "유효" : "무효"}</strong>
                <RecordLine record={record} />
                {!record.is_valid && record.invalidation_type && (
                  <small>
                    {PREPARATION_INVALIDATION_LABELS[record.invalidation_type]}: {record.invalidation_reason}
                    {record.invalidated_at
                      ? ` (${record.invalidated_by_name ?? "시스템"} · ${formatSeoulDateTime(record.invalidated_at)})`
                      : ""}
                  </small>
                )}
              </li>
            ))}
          </ol>
        </details>
      )}
    </section>
  );
}
