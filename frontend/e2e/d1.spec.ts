import { expect, test } from "@playwright/test";
import { E2E_ADMIN_ID, E2E_ADMIN_PASSWORD, readSeed } from "./env";
import { appointmentCard, login, openWeekOf } from "./helpers";

function seoulInput(value: Date): string {
  return new Date(value.getTime() + 9 * 3600_000).toISOString().slice(0, 16);
}

test("D-1 연락 불가·재연락·완료를 저장하고 새 조회와 Risk Dashboard에서 확인한다", async ({ page }) => {
  const seed = readSeed();
  await login(page, E2E_ADMIN_ID, E2E_ADMIN_PASSWORD);
  await openWeekOf(page, seed.preparationDate);
  await appointmentCard(page, seed.preparationStartTime, seed.preparationChartNumber).click();
  let dialog = page.getByRole("dialog");
  await dialog.getByRole("button", { name: "D-1 확인", exact: true }).click();
  let panel = dialog.getByRole("region", { name: "D-1 검사 확인" });
  await expect(panel.getByText("새 연락·확인 기록")).toBeVisible();
  await panel.getByLabel("연락 결과").selectOption("UNREACHABLE");
  await panel.getByLabel("연락 시도시각 (서울)").fill(seoulInput(new Date(Date.now() - 300_000)));
  await panel.getByLabel("재연락 예정시각 (서울)").fill(seoulInput(new Date(Date.now() + 3600_000)));
  await panel.getByLabel("메모", { exact: true }).fill("E2E 합성 재연락");
  await panel.getByRole("button", { name: "연락·확인 기록 저장" }).click();
  await expect(panel.getByLabel("D-1 상태")).toHaveText("재연락 필요");
  await dialog.getByLabel("닫기", { exact: true }).click();
  await page.getByRole("button", { name: "확인 업무", exact: true }).click();
  const risk = page.getByRole("region", { name: "D-1 Risk Dashboard" });
  const due = new Date(`${seed.preparationDate}T00:00:00Z`);
  due.setUTCDate(due.getUTCDate() - 1);
  await risk.getByLabel("업무일").fill(due.toISOString().slice(0, 10));
  const row = risk.getByRole("listitem").filter({ hasText: seed.preparationChartNumber });
  await expect(row).toContainText("연락 불가");
  await expect(row).toContainText("담당");
  await row.scrollIntoViewIfNeeded();
  await page.screenshot({ path: "../docs/qa/2026-10-14-d1-risk.png", fullPage: true });
  await row.click();
  dialog = page.getByRole("dialog");
  panel = dialog.getByRole("region", { name: "D-1 검사 확인" });
  await expect(panel.getByLabel("D-1 상태")).toHaveText("재연락 필요");
  await panel.getByLabel("연락 결과").selectOption("PHONE");
  await panel.getByLabel("환자 의사").selectOption("PROCEED");
  await panel.getByLabel("업무 상태").selectOption("COMPLETED");
  await panel.getByLabel("연락 시도시각 (서울)").fill(seoulInput(new Date(Date.now() - 60_000)));
  // 필수 확인 누락은 Backend가 거부한다.
  await panel.getByRole("button", { name: "연락·확인 기록 저장" }).click();
  await expect(panel.getByRole("alert")).toContainText("마쳐야 D-1 완료");
  await panel.getByLabel("금식 확인", { exact: true }).check();
  await panel.getByLabel("약제 안내·복용 확인", { exact: true }).check();
  await panel.getByLabel("내원시간 재안내", { exact: true }).check();
  await panel.getByRole("button", { name: "연락·확인 기록 저장" }).click();
  await expect(panel.getByLabel("D-1 상태")).toHaveText("D-1 완료");
  await expect(panel.getByText("D-1 상태를 불러오는 중입니다.", { exact: true })).toHaveCount(0);
  await panel.getByRole("heading", { name: "D-1 검사 확인", exact: true }).scrollIntoViewIfNeeded();
  await page.screenshot({ path: "../docs/qa/2026-10-14-d1-detail.png", fullPage: true });
  await panel.getByText("D-1 업무·시도 이력 2건").click();
  await expect(panel).toContainText("E2E 합성 재연락");
  await expect(panel).toContainText("확인 완료");
  await page.screenshot({ path: "../docs/qa/2026-10-14-d1-complete.png", fullPage: true });
  await dialog.getByLabel("닫기", { exact: true }).click();
  await expect(row).toHaveCount(0);
  await risk.getByLabel("미완료만").uncheck();
  await expect(row).toContainText("D-1 완료");
});
