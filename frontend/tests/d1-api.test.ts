import assert from "node:assert/strict";
import test from "node:test";
import { d1Api, d1SeoulTimestamp, type D1Task } from "../src/d1Api.ts";

test("D-1 시각 입력은 PC Timezone과 무관하게 서울 시각으로 보낸다", () => {
  assert.equal(d1SeoulTimestamp("2026-10-14T15:00"), "2026-10-14T06:00:00.000Z");
  assert.equal(d1SeoulTimestamp(""), null);
});

test("D-1 기록은 독립 Endpoint에 업무 버전과 CSRF를 보낸다", async (t) => {
  const calls: Array<{ path: string; init?: RequestInit }> = [];
  t.mock.method(globalThis, "fetch", async (input: RequestInfo | URL, init?: RequestInit) => {
    calls.push({ path: String(input), init });
    return new Response(JSON.stringify({}), { headers: { "Content-Type": "application/json" } });
  });
  await d1Api.ensure("apt/1", "synthetic-csrf");
  await d1Api.record("apt/1", { id: "task-1", version: 3 } as D1Task, {
    contact: "UNREACHABLE", intent: "UNKNOWN", state: "RECONTACT_REQUIRED",
    fasting_confirmed: false, bowel_prep_confirmed: false, medication_confirmed: false,
    arrival_confirmed: false, assignee_user_id: "synthetic-user", attempted_at: "2026-10-14T04:00:00Z",
    recall_at: "2026-10-14T06:00:00Z", memo: "합성 재연락",
  }, "synthetic-csrf");
  await d1Api.queue("2026-10-14");
  assert.equal(calls[0].path, "/api/appointments/apt%2F1/d1/task");
  assert.equal(calls[1].path, "/api/appointments/apt%2F1/d1/attempts");
  const body = JSON.parse(String(calls[1].init?.body));
  assert.equal(body.task_id, "task-1"); assert.equal(body.version, 3);
  assert.equal(body.workflow_state, undefined);
  assert.equal(new Headers(calls[1].init?.headers).get("X-CSRF-Token"), "synthetic-csrf");
  assert.equal(calls[2].path, "/api/d1/queue?work_date=2026-10-14");
});
