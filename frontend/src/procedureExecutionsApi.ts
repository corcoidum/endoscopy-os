import { apiRequest } from "./api.ts";

export type Outcome = "COMPLETED" | "ABORTED" | "NOT_PERFORMED";
export type BowelPreparation = "ADEQUATE" | "INADEQUATE" | "NOT_ASSESSED";
export type ExecutionStatus = "COMPLETED" | "PARTIAL" | "ABORTED";
export const executionStatusLabels: Record<ExecutionStatus, string> = {
  COMPLETED: "완료",
  PARTIAL: "부분 완료",
  ABORTED: "중단",
};


export type SaveExecution = {
  row_version: number;
  upper_outcome: Outcome | null;
  colon_outcome: Outcome | null;
  started_at: string;
  ended_at: string;
  bowel_preparation: BowelPreparation | null;
  interruption_reason: string | null;
  memo: string | null;
};

export type ProcedureExecution = Omit<SaveExecution, "row_version"> & {
  id: string;
  status: ExecutionStatus;
  recorded_by_name: string;
  recorded_at: string;
};

const path = (appointmentId: string) =>
  `/api/appointments/${encodeURIComponent(appointmentId)}/execution`;

export const procedureExecutionsApi = {
  get(id: string) {
    return apiRequest<ProcedureExecution | null>(path(id));
  },
  save(id: string, payload: SaveExecution, csrfToken: string) {
    return apiRequest<ProcedureExecution>(path(id), {
      method: "POST",
      body: payload,
      csrfToken,
    });
  },
};
