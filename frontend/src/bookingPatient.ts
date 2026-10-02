import { appointmentsApi } from "./appointmentsApi.ts";
import { patientApi, type PatientDetail } from "./patients.ts";
import type { BookingDraft } from "./scheduler.ts";

export type BookingPatient = { id: string; created: boolean };

type DraftIdentity = Pick<BookingDraft, "name" | "chartNumber" | "dateOfBirth" | "sex">;

/** 같은 차트번호로 등록된 환자와 입력값이 다른 항목을 등록값과 함께 적는다. */
export function patientMismatchMessage(draft: DraftIdentity, existing: PatientDetail): string {
  const sex = draft.sex === "여" ? "FEMALE" : "MALE";
  const differences: string[] = [];
  if (existing.name.trim() !== draft.name.trim()) {
    differences.push(`이름(등록: ${existing.name})`);
  }
  if (existing.birth_date !== draft.dateOfBirth) {
    differences.push(`생년월일(등록: ${existing.birth_date})`);
  }
  if (existing.sex !== sex) {
    differences.push(`성별(등록: ${existing.sex === "FEMALE" ? "여" : "남"})`);
  }
  const chart = draft.chartNumber.trim();
  if (!existing.is_active) {
    return `차트번호 ${chart}는 비활성화된 환자입니다. 환자 History에서 다시 활성화한 뒤 예약해 주세요.`;
  }
  return (
    `차트번호 ${chart}는 이미 다른 정보로 등록된 환자입니다: ${differences.join(", ")}. ` +
    "입력값을 확인하거나, 등록 정보가 틀렸다면 환자 History에서 정정한 뒤 예약해 주세요."
  );
}

/**
 * 예약할 환자를 정한다.
 * - 이름·차트번호·생년월일·성별이 모두 같은 기존 환자가 있으면 그 환자로 예약한다.
 * - 같은 차트번호가 다른 정보로 있으면 다른 환자에게 예약되지 않도록 멈춘다.
 * - 처음 보는 차트번호면 새 환자로 등록한다(`patient.create` 권한 필요).
 */
export async function resolveBookingPatient(
  draft: DraftIdentity,
  csrfToken: string,
  canCreatePatient: boolean,
): Promise<BookingPatient> {
  const exact = await appointmentsApi.findExactPatient(draft);
  if (exact) return { id: exact.id, created: false };

  const chartNumber = draft.chartNumber.trim();
  const availability = await patientApi.chartNumberAvailability(chartNumber);
  if (!availability.available && availability.existing_patient_id) {
    const existing = await patientApi.get(availability.existing_patient_id);
    throw new Error(patientMismatchMessage(draft, existing));
  }
  if (!canCreatePatient) {
    throw new Error(
      "등록되지 않은 환자입니다. 환자 등록 권한이 있는 직원이 먼저 환자를 등록하거나 예약을 저장해 주세요.",
    );
  }
  const created = await patientApi.create(
    {
      chart_number: chartNumber,
      name: draft.name.trim(),
      birth_date: draft.dateOfBirth,
      sex: draft.sex === "여" ? "FEMALE" : "MALE",
      phone: "",
      special_notes: "",
    },
    csrfToken,
  );
  return { id: created.patient.id, created: true };
}
