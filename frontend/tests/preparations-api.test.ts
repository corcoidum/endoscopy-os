import assert from "node:assert/strict";
import test from "node:test";
import { ApiError } from "../src/api.ts";
import {
  PREPARATION_STATE_LABELS,
  preparationErrorMessage,
  preparationNeedsReload,
  preparationsApi,
} from "../src/preparationsApi.ts";

test("준비 상태는 준비 전·준비 완료·준비 보류로 구분해 보여 준다", () => {
  assert.deepEqual(PREPARATION_STATE_LABELS, {
    NOT_READY: "준비 전",
    READY: "준비 완료",
    ON_HOLD: "준비 보류",
  });
});

test("Gate 미충족·이미 완료 응답은 최신 상태를 다시 받고, 권한 부족은 다시 받지 않는다", () => {
  assert.equal(preparationNeedsReload(new ApiError(409, "", "PREPARATION_INCOMPLETE")), true);
  assert.equal(preparationNeedsReload(new ApiError(409, "", "PREPARATION_ALREADY_READY")), true);
  assert.equal(preparationNeedsReload(new ApiError(403, "", "PERMISSION_DENIED")), false);
  assert.match(
    preparationErrorMessage(new ApiError(403, "x", "PERMISSION_DENIED")),
    /내시경 담당이나 관리자/,
  );
  // Gate 미충족 메시지는 Backend가 빠진 항목을 적어 보내므로 그대로 보여 준다.
  const incomplete = "준비 완료 전에 끝내야 할 항목이 있습니다: 약제 확인(실제 중단 확인 필요)";
  assert.equal(
    preparationErrorMessage(new ApiError(409, incomplete, "PREPARATION_INCOMPLETE")),
    incomplete,
  );
});

test("준비 완료 기록은 CSRF와 함께 예약별 경로로 보낸다", async (t) => {
  const calls: Array<{ input: string; init?: RequestInit }> = [];
  t.mock.method(globalThis, "fetch", async (input: RequestInfo | URL, init?: RequestInit) => {
    calls.push({ input: String(input), init });
    return new Response(JSON.stringify({ state: "READY" }), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  });

  await preparationsApi.markReady("apt-1", "csrf-token");
  await preparationsApi.withdraw("apt-1", "잘못 기록", "csrf-token");
  assert.equal(calls[0].input, "/api/appointments/apt-1/preparation/ready");
  assert.equal(calls[0].init?.method, "POST");
  assert.equal(new Headers(calls[0].init?.headers).get("X-CSRF-Token"), "csrf-token");
  assert.equal(calls[1].input, "/api/appointments/apt-1/preparation/withdraw");
  assert.deepEqual(JSON.parse(String(calls[1].init?.body)), { reason: "잘못 기록" });
});
