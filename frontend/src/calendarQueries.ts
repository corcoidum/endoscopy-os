// Backend는 (end_date - start_date)가 이 일수를 넘으면 DATE_RANGE_INVALID를 돌려준다.
// backend/app/services/appointments.py의 MAX_APPOINTMENT_RANGE_DAYS와 맞춘다.
export const MAX_QUERY_RANGE_DAYS = 42;

type RangeQuery = { startDate: string; endDate: string };

const DAY_MS = 86400000;
const iso = (d: Date) => d.toISOString().slice(0, 10);
const add = (d: Date, days: number) => new Date(d.getTime() + days * DAY_MS);

function chunked(start: Date, end: Date): RangeQuery[] {
  const queries: RangeQuery[] = [];
  for (let cursor = start; cursor <= end;) {
    const chunkEnd = new Date(
      Math.min(add(cursor, MAX_QUERY_RANGE_DAYS).getTime(), end.getTime()),
    );
    queries.push({ startDate: iso(cursor), endDate: iso(chunkEnd) });
    cursor = add(chunkEnd, 1);
  }
  return queries;
}

/** 임의 기간을 API 한도 안의 조회로 나눈다. */
export function rangeQueries(startDate: string, endDate: string): RangeQuery[] {
  return chunked(
    new Date(`${startDate}T12:00:00Z`),
    new Date(`${endDate}T12:00:00Z`),
  );
}

// 앞뒤 달 Cell을 포함하되, 한도를 넘는 기간만 나눠서 조회한다.
export function calendarQueries(view: string, value: string) {
  const date = new Date(`${value}T12:00:00Z`);
  let start = date;
  let end = date;
  if (view === "month") {
    const first = new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth(), 1, 12));
    const last = new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth() + 1, 0, 12));
    start = add(first, -((first.getUTCDay() + 6) % 7));
    end = add(last, (7 - last.getUTCDay()) % 7);
  } else if (view !== "day") {
    start = add(date, -((date.getUTCDay() + 6) % 7));
    end = add(start, 5);
  }
  return chunked(start, end);
}
