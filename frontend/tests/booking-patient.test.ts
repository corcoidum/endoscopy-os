import assert from "node:assert/strict";
import test from "node:test";
import { patientMismatchMessage, resolveBookingPatient } from "../src/bookingPatient.ts";
import type { PatientDetail } from "../src/patients.ts";

const draft = {
  name: "합성기환",
  chartNumber: " SYN-NEW-0001 ",
  dateOfBirth: "1978-11-05",
  sex: "남" as const,
};

const registered: PatientDetail = {
  id: "patient-1",
  chart_number: "SYN-NEW-0001",
  name: "합성기한",
  birth_date: "1978-11-15",
  sex: "MALE",
  age: 47,
  age_method: "FULL_AGE",
  age_reference_date: "2026-10-02",
  cancellation_count: 0,
  no_show_count: 0,
  requires_booking_review: false,
  is_active: true,
  row_version: 1,
  phone: null,
  special_notes: null,
  created_at: "2026-10-01T00:00:00Z",
  updated_at: "2026-10-01T00:00:00Z",
};

type Route = (url: string, init?: RequestInit) => unknown;

function mockApi(t: { mock: { method: (...args: never[]) => unknown } }, routes: Route) {
  const calls: Array<{ url: string; init?: RequestInit }> = [];
  (t.mock.method as (target: object, name: string, fn: unknown) => unknown)(
    globalThis,
    "fetch",
    async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      calls.push({ url, init });
      const body = routes(url, init);
      return new Response(JSON.stringify(body), {
        status: init?.method === "POST" ? 201 : 200,
        headers: { "Content-Type": "application/json" },
      });
    },
  );
  return calls;
}

test("처음 보는 차트번호는 새 환자로 등록한 뒤 그 환자로 예약한다", async (t) => {
  const calls = mockApi(t, (url) => {
    if (url.startsWith("/api/patients?")) return { items: [] };
    if (url.startsWith("/api/patients/chart-number-availability")) {
      return { available: true, existing_patient_id: null };
    }
    if (url === "/api/patients") return { patient: { ...registered, id: "new-id" }, warnings: [] };
    throw new Error(`예상하지 못한 요청 ${url}`);
  });

  const patient = await resolveBookingPatient(draft, "csrf-token", true);
  assert.deepEqual(patient, { id: "new-id", created: true });
  const create = calls.find((call) => call.url === "/api/patients");
  assert.ok(create);
  assert.equal(new Headers(create.init?.headers).get("X-CSRF-Token"), "csrf-token");
  assert.deepEqual(JSON.parse(String(create.init?.body)), {
    chart_number: "SYN-NEW-0001",
    name: "합성기환",
    birth_date: "1978-11-05",
    sex: "MALE",
    phone: null,
    special_notes: null,
  });
});

test("네 가지가 모두 같은 기존 환자가 있으면 새로 등록하지 않는다", async (t) => {
  const calls = mockApi(t, (url) => {
    if (url.startsWith("/api/patients?")) {
      return {
        items: [{ ...registered, name: "합성기환", birth_date: "1978-11-05" }],
      };
    }
    throw new Error(`예상하지 못한 요청 ${url}`);
  });
  assert.deepEqual(await resolveBookingPatient(draft, "csrf-token", true), {
    id: "patient-1",
    created: false,
  });
  assert.equal(calls.length, 1);
});

test("같은 차트번호가 다른 정보로 있으면 다른 항목을 알려 주고 멈춘다", async (t) => {
  const calls = mockApi(t, (url) => {
    if (url.startsWith("/api/patients?")) return { items: [] };
    if (url.startsWith("/api/patients/chart-number-availability")) {
      return { available: false, existing_patient_id: "patient-1", existing_patient_active: true };
    }
    if (url === "/api/patients/patient-1") return registered;
    throw new Error(`예상하지 못한 요청 ${url}`);
  });
  await assert.rejects(resolveBookingPatient(draft, "csrf-token", true), (error: Error) => {
    assert.match(error.message, /이미 다른 정보로 등록된 환자입니다/);
    assert.match(error.message, /이름\(등록: 합성기한\)/);
    assert.match(error.message, /생년월일\(등록: 1978-11-15\)/);
    assert.doesNotMatch(error.message, /성별/);
    return true;
  });
  assert.equal(calls.some((call) => call.init?.method === "POST"), false);
});

test("환자 등록 권한이 없으면 새 환자를 만들지 않는다", async (t) => {
  mockApi(t, (url) => {
    if (url.startsWith("/api/patients?")) return { items: [] };
    return { available: true, existing_patient_id: null };
  });
  await assert.rejects(
    resolveBookingPatient(draft, "csrf-token", false),
    /환자 등록 권한이 있는 직원/,
  );
});

test("비활성 환자의 차트번호는 다시 활성화를 안내한다", () => {
  assert.match(
    patientMismatchMessage(draft, { ...registered, is_active: false }),
    /비활성화된 환자입니다/,
  );
});
