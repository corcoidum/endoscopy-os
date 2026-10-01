import { expect, test } from "@playwright/test";
import { E2E_ADMIN_ID, E2E_ADMIN_PASSWORD, readSeed } from "./env";
import { appointmentCard, login, openWeekOf } from "./helpers";

test("이중확인이 끝난 위내시경 예약을 준비 완료로 기록하고 사유와 함께 취소한다", async ({
  page,
}) => {
  const seed = readSeed();
  await login(page, E2E_ADMIN_ID, E2E_ADMIN_PASSWORD);
  await openWeekOf(page, seed.preparationDate);
  const card = appointmentCard(page, seed.preparationStartTime, seed.preparationChartNumber);
  await card.click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("button", { name: "준비·약제", exact: true }).click();

  const panel = dialog.getByRole("region", { name: "검사 준비 완료" });
  const state = panel.getByLabel(/^준비 상태 /);
  await expect(state).toHaveText("준비 전");
  const checks = panel.getByRole("list", { name: "준비 완료 조건" });
  await expect(checks).toContainText("1·2차 확인 완료");
  await expect(checks).toContainText("약제 확인 대상 아님");

  // 1. Gate를 모두 통과했으므로 준비 완료를 기록할 수 있다.
  await panel.getByRole("button", { name: "준비 완료 기록" }).click();
  await expect(page.locator(".toast")).toContainText("준비 완료를 기록했습니다");
  await expect(state).toHaveText("준비 완료");
  await expect(card).toContainText("준비완료");

  // 2. 잘못 기록했다면 사유와 함께 취소하고, 이력은 남는다.
  await panel.getByRole("button", { name: "준비 완료 취소" }).click();
  await panel.getByLabel("취소 사유").fill("E2E 다른 예약에 잘못 기록");
  await panel.getByRole("button", { name: "준비 완료 취소" }).click();
  await expect(state).toHaveText("준비 전");
  await panel.getByText(/^준비 완료 이력/).click();
  await expect(panel.getByRole("list", { name: "준비 완료 이력" })).toContainText(
    "준비 완료 취소: E2E 다른 예약에 잘못 기록",
  );
});

test("이중확인 전 예약은 준비 완료 버튼이 막혀 있다", async ({ page }) => {
  const seed = readSeed();
  await login(page, E2E_ADMIN_ID, E2E_ADMIN_PASSWORD);
  // 일정 예외 시험 예약은 이중확인을 하지 않는다.
  await openWeekOf(page, seed.overrideDate);
  await page
    .getByRole("button", { name: new RegExp(`^${seed.overrideStartTime}부터 .*, ${seed.chartNumber}-B, `) })
    .click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("button", { name: "준비·약제", exact: true }).click();
  const panel = dialog.getByRole("region", { name: "검사 준비 완료" });
  await expect(panel.getByRole("list", { name: "준비 완료 조건" })).toContainText("1차 확인 전");
  await expect(panel.getByRole("button", { name: "준비 완료 기록" })).toBeDisabled();
});
