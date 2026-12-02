import { expect, test } from "@playwright/test";
import { E2E_ADMIN_ID, E2E_ADMIN_PASSWORD } from "./env";
import { appointmentCard, login } from "./helpers";

test("위·대장 계획을 보존하고 위만 시행한 부분 완료 결과를 다시 조회한다", async ({ page }) => {
  const day = process.env.E2E_EXECUTION_DATE;
  if (!day) throw new Error("scripts/e2e.sh 또는 scripts/e2e.ps1로 과거 합성 예약을 준비해 주세요.");

  const openRecord = async () => {
    await page.locator('button[title="이전 주"]').click();
    const card = appointmentCard(page, "10:30", "SYN-PT-0003");
    await expect(card).toBeVisible();
    await card.click();
    const dialog = page.getByRole("dialog");
    // 상세의 준비 계획 제목은 변경하지 않는다.
    await expect(dialog.locator(".appointment-detail__schedule")).toContainText("위");
    await expect(dialog.locator(".appointment-detail__schedule")).toContainText("대장");
    await dialog.getByRole("button", { name: "이력·결과", exact: true }).click();
    return dialog;
  };

  await login(page, E2E_ADMIN_ID, E2E_ADMIN_PASSWORD);
  const first = await openRecord();
  const panel = first.getByRole("region", { name: "실제 검사 결과", exact: true });
  await panel.getByLabel("위내시경 시행 결과").selectOption("COMPLETED");
  await panel.getByLabel("대장내시경 시행 결과").selectOption("NOT_PERFORMED");
  await panel.getByLabel("실제 시작 (한국 시간)").fill(`${day}T10:32`);
  await panel.getByLabel("실제 종료 (한국 시간)").fill(`${day}T10:30`);
  await panel.getByRole("button", { name: "검사 결과 저장" }).click();
  await expect(panel.getByRole("alert")).toContainText("종료 시각은 시작 시각보다 늦어야");
  await panel.getByLabel("실제 종료 (한국 시간)").fill(`${day}T10:40`);
  await panel.getByRole("button", { name: "검사 결과 저장" }).click();
  await expect(panel.getByText("부분 완료", { exact: true })).toBeVisible();
  await expect(first.getByRole("button", { name: "예약 취소", exact: true })).toHaveCount(0);

  await page.reload();
  const persisted = await openRecord();
  const saved = persisted.getByRole("region", { name: "실제 검사 결과", exact: true });
  await expect(saved.getByText("부분 완료", { exact: true })).toBeVisible();
  await expect(saved.getByText("미시행", { exact: true })).toBeVisible();
  await expect(saved.getByRole("button", { name: "검사 결과 저장" })).toHaveCount(0);
  if (process.env.E2E_EXECUTION_SCREENSHOT) {
    await persisted.screenshot({ path: process.env.E2E_EXECUTION_SCREENSHOT });
  }
});
