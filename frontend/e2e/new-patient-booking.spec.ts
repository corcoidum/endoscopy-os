import { expect, test } from "@playwright/test";
import { E2E_ADMIN_ID, E2E_ADMIN_PASSWORD, readSeed } from "./env";
import { login } from "./helpers";

const WEEKDAYS = ["일", "월", "화", "수", "목", "금", "토"];

function seoulToday(): string {
  return new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Seoul" }).format(new Date());
}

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

test("등록되지 않은 환자는 예약 저장 때 새 환자로 등록하고, 차트번호가 겹치면 막는다", async ({
  page,
}) => {
  const seed = readSeed();
  const chartNumber = `SYN-E2E-NEW-${seed.runStamp}`;
  await login(page, E2E_ADMIN_ID, E2E_ADMIN_PASSWORD);

  const fillIdentity = async (name: string, birth: string) => {
    await page.getByRole("button", { name: /새 예약/ }).click();
    const wizard = page.getByRole("dialog");
    await wizard.getByPlaceholder("이름 입력").fill(name);
    await wizard.getByPlaceholder("차트번호 입력").fill(chartNumber);
    await wizard.getByPlaceholder("YYYYMMDD").fill(birth);
    await wizard.getByRole("button", { name: "남", exact: true }).click();
    const steps = wizard.getByRole("navigation", { name: "예약 등록 단계" });
    await steps.getByRole("button", { name: /검사 종류와 일정/ }).click();
    await wizard.getByRole("button", { name: /^위\s*30분 점유/ }).click();
    for (let index = 0; index < monthsBetween(seoulToday(), seed.calendarCheckDate); index += 1) {
      await wizard.getByRole("button", { name: "다음 달" }).click();
    }
    await wizard
      .locator(`.booking-calendar__cell[aria-label^="${koreanDateLabel(seed.calendarCheckDate)} "]`)
      .click();
    await expect(wizard.locator(".slot-picker button.is-selected")).toBeVisible();
    await steps.getByRole("button", { name: /예약금/ }).click();
    await wizard.getByText("미납으로 예약").click();
    await steps.getByRole("button", { name: /최종 확인/ }).click();
    await wizard.getByRole("button", { name: "예약 저장" }).click();
    return wizard;
  };

  // 1. 처음 보는 차트번호는 새 환자로 등록하고 예약한다.
  await fillIdentity("합성신규", "19781105");
  await expect(page.locator(".toast")).toContainText("합성신규님을 신규 환자로 등록하고 예약을 저장했습니다");
  // 저장하면 화면이 그 예약의 주로 이동한다.
  await expect(
    page.getByRole("button", { name: new RegExp(`, 합성신규, ${chartNumber}, `) }),
  ).toBeVisible();

  // 2. 같은 차트번호를 다른 생년월일로 넣으면 다른 환자에게 예약되지 않도록 막는다.
  const wizard = await fillIdentity("합성신규", "19781115");
  const mismatch = wizard.getByRole("alert").filter({ hasText: "이미 다른 정보로 등록된 환자입니다" });
  await expect(mismatch).toContainText("생년월일(등록: 1978-11-05)");
});
