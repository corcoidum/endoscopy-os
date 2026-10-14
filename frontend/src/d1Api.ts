import { apiRequest } from "./api.ts";
import type { AppointmentResponse } from "./appointmentsApi.ts";

export type D1State = "POLICY_UNSET" | "NOT_DUE" | "PENDING" | "IN_PROGRESS" | "RECONTACT_REQUIRED" | "RE_REVIEW_REQUIRED" | "COMPLETED" | "ENDED";
export const D1_LABELS: Record<D1State, string> = {
  POLICY_UNSET: "산정정책 미설정", NOT_DUE: "대상일 전", PENDING: "연락 대기",
  IN_PROGRESS: "확인 중", RECONTACT_REQUIRED: "재연락 필요", RE_REVIEW_REQUIRED: "재확인 필요",
  COMPLETED: "D-1 완료", ENDED: "업무 종료",
};
export function d1PolicyLabel(policy: string | null): string {
  return policy === "CALENDAR_DAY" ? "달력상 검사 전날" : policy === "PREVIOUS_OPERATION_DAY" ? "검사 직전 운영일" : "정책 미설정";
}
export type D1AttemptDraft = {
  contact: "PHONE" | "SMS" | "UNREACHABLE";
  intent: "PROCEED" | "CHANGE" | "CANCEL" | "UNKNOWN";
  state: "IN_PROGRESS" | "RECONTACT_REQUIRED" | "COMPLETED";
  fasting_confirmed: boolean;
  bowel_prep_confirmed: boolean;
  medication_confirmed: boolean;
  arrival_confirmed: boolean;
  assignee_user_id: string;
  attempted_at: string;
  recall_at: string | null;
  memo: string;
};
export type D1Attempt = Omit<D1AttemptDraft, "memo"> & {
  id: string; sequence: number; assignee_name: string; recorded_by_name: string;
  recorded_at: string; confirmed_at: string | null;
  appointment_version: number;
  memo: string | null;
};
export type D1Task = {
  id: string; service_date: string; due_date: string; policy: string; appointment_version: number;
  version: number; ended_at: string | null; ended_reason: string | null; ended_by_name: string | null;
  write_fingerprint: string;
  closures: { appointment_version: number; ended_at: string; reason: string; actor_user_id: string }[];
  attempts: D1Attempt[];
};
export type D1Status = {
  appointment: AppointmentResponse; policy: string | null; warning: string | null;
  due_date: string | null; calendar_day_before: string; state: D1State; risk_reasons: string[];
  current: D1Task | null; history: D1Task[]; assignees: { id: string; name: string }[];
};
export type D1Queue = { work_date: string; policy: string | null; warning: string | null; items: D1Status[] };
const path = (id: string) => `/api/appointments/${encodeURIComponent(id)}/d1`;
export const d1Api = {
  status(id: string) { return apiRequest<D1Status>(path(id)); },
  ensure(id: string, csrfToken: string) { return apiRequest<D1Status>(`${path(id)}/task`, { method: "POST", csrfToken }); },
  record(id: string, task: D1Task, draft: D1AttemptDraft, csrfToken: string) {
    return apiRequest<D1Status>(`${path(id)}/attempts`, {
      method: "POST", csrfToken, body: { ...draft, task_id: task.id, version: task.version, expected_fingerprint: task.write_fingerprint },
    });
  },
  queue(workDate: string) { return apiRequest<D1Queue>(`/api/d1/queue?work_date=${encodeURIComponent(workDate)}`); },
};

/** datetime-local은 원내 서울 벽시계로 해석한다. 실행 PC의 Timezone을 사용하지 않는다. */
export function d1SeoulTimestamp(value: string): string | null {
  return value ? new Date(`${value}:00+09:00`).toISOString() : null;
}
