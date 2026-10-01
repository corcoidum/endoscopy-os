import { ApiError, apiRequest } from "./api.ts";

export type PreparationState = "NOT_READY" | "READY" | "ON_HOLD";
export type PreparationInvalidationType =
  | "CORE_CHANGED"
  | "VERIFICATION_CHANGED"
  | "MEDICATION_CHANGED"
  | "WITHDRAWN";

export type PreparationCheck = {
  code: "VERIFICATION" | "MEDICATION";
  label: string;
  satisfied: boolean;
  state: string;
  detail: string;
};

export type PreparationRecord = {
  id: string;
  is_valid: boolean;
  gate_snapshot: Record<string, string>;
  ready_by_user_id: string;
  ready_by_name: string;
  ready_at: string;
  invalidated_at: string | null;
  invalidated_by_name: string | null;
  invalidation_type: PreparationInvalidationType | null;
  invalidation_reason: string | null;
};

export type PreparationStatus = {
  appointment_id: string;
  workflow_state: "BOOKED" | "CANCELLED" | "NO_SHOW";
  state: PreparationState;
  checks: PreparationCheck[];
  can_mark_ready: boolean;
  current: PreparationRecord | null;
  history: PreparationRecord[];
};

export const PREPARATION_STATE_LABELS: Record<PreparationState, string> = {
  NOT_READY: "준비 전",
  READY: "준비 완료",
  ON_HOLD: "준비 보류",
};

export const PREPARATION_STATE_TONES: Record<PreparationState, "neutral" | "warning" | "success"> = {
  NOT_READY: "neutral",
  READY: "success",
  ON_HOLD: "warning",
};

export const PREPARATION_INVALIDATION_LABELS: Record<PreparationInvalidationType, string> = {
  CORE_CHANGED: "핵심정보 변경",
  VERIFICATION_CHANGED: "이중확인 정정",
  MEDICATION_CHANGED: "약제 기록 변경",
  WITHDRAWN: "준비 완료 취소",
};

// 다른 사용자가 먼저 바꿨을 수 있는 응답. 최신 상태를 다시 받는다.
const RELOAD_CODES = new Set([
  "PREPARATION_INCOMPLETE",
  "PREPARATION_ALREADY_READY",
  "PREPARATION_NOT_READY",
  "APPOINTMENT_NOT_ACTIVE",
]);

export function preparationNeedsReload(error: unknown): boolean {
  return error instanceof ApiError && error.code !== null && RELOAD_CODES.has(error.code);
}

export function preparationErrorMessage(error: unknown): string {
  if (!(error instanceof ApiError)) {
    return error instanceof Error ? error.message : "준비 완료를 저장하지 못했습니다.";
  }
  if (error.code === "PERMISSION_DENIED") {
    return "준비 완료를 기록할 권한이 없습니다. 내시경 담당이나 관리자에게 요청해 주세요.";
  }
  if (error.code === "VALIDATION_ERROR") return "취소 사유를 입력해 주세요.";
  return error.message;
}

const preparationPath = (appointmentId: string, suffix = "") =>
  `/api/appointments/${encodeURIComponent(appointmentId)}/preparation${suffix}`;

export const preparationsApi = {
  status(appointmentId: string) {
    return apiRequest<PreparationStatus>(preparationPath(appointmentId));
  },

  markReady(appointmentId: string, csrfToken: string) {
    return apiRequest<PreparationStatus>(preparationPath(appointmentId, "/ready"), {
      method: "POST",
      csrfToken,
    });
  },

  withdraw(appointmentId: string, reason: string, csrfToken: string) {
    return apiRequest<PreparationStatus>(preparationPath(appointmentId, "/withdraw"), {
      method: "POST",
      csrfToken,
      body: { reason },
    });
  },
};
