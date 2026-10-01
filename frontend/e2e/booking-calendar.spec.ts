import { expect, test } from "@playwright/test";
import { E2E_ADMIN_ID, E2E_ADMIN_PASSWORD, readSeed } from "./env";
import { login } from "./helpers";

const WEEKDAYS = ["일", "월", "화", "수", "목", "금", "토"];

function seoulToday(): string {
  return new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Seoul" }).format(new Date());
}

/** 화면의 koreanDateLabel과 같은 형식. */
function koreanDateLabel(value: string): string {
  const [year, month, day] = value.split("-").map(Number);
  const weekday = new Date(Date.UTC(year, month - 1, day)).getUTCDay();
  return `${year}년 ${month}월 ${day}일 ${WEEKDAYS[weekday]}요일`;
}

function monthsBetween(from: string, to: string): number {
  const [fromYear, fromMonth] = from.split("-").map(Number);
  const [toYear, toMonth] = to.split("-").map(Number);
  return (toYear - fromYear) * 12 + (toMonth - fromMonth);
}

test("예약 등록 달력은 주간 보드가 불러오지 않은 날짜의 예약도 센다", async ({ page }) => {
  const seed = readSeed();
  await login(page, E2E_ADMIN_ID, E2E_ADMIN_PASSWORD);

  await page.getByRole("button", { name: /새 예약/ }).click();
  const wizard = page.getByRole("dialog");
  await wizard.getByPlaceholder("이름 입력").fill("합성달력확인");
  await wizard.getByPlaceholder("차트번호 입력").fill(`SYN-CAL-${seed.runStamp}`);
  await wizard.getByPlaceholder("YYYYMMDD").fill("19800101");
  await wizard.getByRole("button", { name: "여", exact: true }).click();
  await wizard
    .getByRole("navigation", { name: "예약 등록 단계" })
    .getByRole("button", { name: /검사 종류와 일정/ })
    .click();

  // 달력은 오늘이 속한 달에서 시작한다.
  for (let index = 0; index < monthsBetween(seoulToday(), seed.calendarCheckDate); index += 1) {
    await wizard.getByRole("button", { name: "다음 달" }).click();
  }
  const cell = wizard.locator(
    `.booking-calendar__cell[aria-label^="${koreanDateLabel(seed.calendarCheckDate)} "]`,
  );
  // 예약 현황을 다 받기 전에는 가능 수 대신 "확인 중"을 보여 준다.
  await expect(cell).toHaveAttribute("title", /위 1\/\d+/);
});
