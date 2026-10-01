import { useEffect, useState } from "react";
import { appointmentsApi } from "./appointmentsApi";
import { rangeQueries } from "./calendarQueries";
import {
  addCalendarDays,
  addCalendarMonths,
  KOREAN_WEEKDAYS,
  koreanDateLabel,
  monthGridDays,
  parseIsoDate,
  seoulTodayIso,
} from "./calendarDates";
import {
  dayAvailability,
  hasShortenedMorning,
  morningHoursLabel,
  type BookingDraft,
} from "./scheduler";
import type { DayPolicyLookup } from "./dayPolicies";
import type { Appointment } from "./data";

export const BOOKING_CALENDAR_WEEKDAYS = ["월", "화", "수", "목", "금", "토", "일"] as const;
/** 예약을 받는 마지막 날(오늘부터 4개월). 자정을 넘긴 화면도 새 날짜를 쓰도록 매번 계산한다. */
export function bookingWindowEnd(today = seoulTodayIso()): string {
  return addCalendarDays(addCalendarMonths(today, 4), -1);
}

export type WindowAppointmentsStatus = "loading" | "ready" | "error";

/**
 * 예약 창(오늘부터 4개월) 전체의 실제 예약을 받는다. 화면 달력이 불러온 기간만으로
 * 날짜별 가능 수를 세면 기간 밖 날짜가 비어 있는 것처럼 보이기 때문이다.
 */
export function useBookingWindowAppointments(
  enabled: boolean,
  revision: number,
): { status: WindowAppointmentsStatus; items: Appointment[] } {
  // 어느 revision의 결과인지 함께 두어, 다시 받는 동안에는 지난 결과를 쓰지 않는다.
  const [loaded, setLoaded] = useState<{
    revision: number;
    status: Exclude<WindowAppointmentsStatus, "loading">;
    items: Appointment[];
  } | null>(null);

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;
    const today = seoulTodayIso();
    void Promise.all(
      rangeQueries(today, bookingWindowEnd(today)).map(({ startDate, endDate }) =>
        appointmentsApi.list(startDate, endDate),
      ),
    )
      .then((pages) => {
        if (!cancelled) setLoaded({ revision, status: "ready", items: pages.flat() });
      })
      .catch(() => {
        if (!cancelled) setLoaded({ revision, status: "error", items: [] });
      });
    return () => {
      cancelled = true;
    };
  }, [enabled, revision]);

  return loaded?.revision === revision
    ? { status: loaded.status, items: loaded.items }
    : { status: "loading", items: [] };
}

export function shortDateLabel(value: string): string {
  const date = parseIsoDate(value);
  return `${date.getMonth() + 1}/${date.getDate()}(${KOREAN_WEEKDAYS[date.getDay()]})`;
}

export function bookingDayTitle(
  availability: ReturnType<typeof dayAvailability>,
  bucket: BookingDraft["bucket"],
): string {
  const label = koreanDateLabel(availability.date);
  if (availability.closed) return `${label} · 휴진`;
  const { policy } = availability;
  const usage =
    bucket === "AFTERNOON_EXCEPTION"
      ? `14시 예외 ${availability.afternoonBooked ? 1 : 0}/1`
      : policy.upperCapacity === null || policy.colonCapacity === null
        ? `운영 ${morningHoursLabel(policy) ?? "미정"}`
        : `위 ${availability.upperCount}/${policy.upperCapacity} · 대장 ${availability.colonCount}/${policy.colonCapacity}`;
  const starts = availability.availableStarts.length
    ? `가능 ${availability.availableStarts.join(", ")}`
    : "가능 시간 없음";
  return `${label} · ${usage} · ${starts}`;
}

export function BookingDatePicker({
  draft,
  appointments,
  dayPolicy,
  excludeAppointmentId,
  appointmentsStatus = "ready",
  onSelectDate,
}: {
  draft: BookingDraft;
  appointments: Appointment[];
  dayPolicy: DayPolicyLookup;
  excludeAppointmentId?: string;
  // 예약 현황을 다 받기 전이나 실패했을 때는 날짜별 가능 수를 보여 주지 않는다.
  appointmentsStatus?: WindowAppointmentsStatus;
  onSelectDate: (date: string) => void;
}) {
  const countsKnown = appointmentsStatus === "ready";
  const today = seoulTodayIso();
  const windowEnd = bookingWindowEnd(today);
  const [visibleMonth, setVisibleMonth] = useState(() =>
    addCalendarMonths(draft.date, 0),
  );
  const { year, month, days } = monthGridDays(visibleMonth);
  const availabilityFor = (date: string) =>
    dayAvailability(draft, appointments, date, dayPolicy(date), excludeAppointmentId);
  const selected = availabilityFor(draft.date);

  const nextAvailable: ReturnType<typeof dayAvailability>[] = [];
  for (
    let date =
      draft.date >= today ? addCalendarDays(draft.date, 1) : today;
    countsKnown && date <= windowEnd && nextAvailable.length < 3;
    date = addCalendarDays(date, 1)
  ) {
    const availability = availabilityFor(date);
    if (availability.availableStarts.length > 0) nextAvailable.push(availability);
  }

  const selectDate = (date: string) => {
    setVisibleMonth(addCalendarMonths(date, 0));
    onSelectDate(date);
  };

  return (
    <div className="booking-calendar">
      <div className="booking-calendar__header">
        <button
          type="button"
          className="booking-calendar__nav"
          aria-label="이전 달"
          disabled={visibleMonth <= addCalendarMonths(today, 0)}
          onClick={() => setVisibleMonth(addCalendarMonths(visibleMonth, -1))}
        >
          ‹
        </button>
        <strong>
          {year}년 {month + 1}월
        </strong>
        <button
          type="button"
          className="booking-calendar__nav"
          aria-label="다음 달"
          disabled={visibleMonth >= addCalendarMonths(windowEnd, 0)}
          onClick={() => setVisibleMonth(addCalendarMonths(visibleMonth, 1))}
        >
          ›
        </button>
        <span>선택: {koreanDateLabel(draft.date)}</span>
      </div>
      <div className="booking-calendar__grid">
        {BOOKING_CALENDAR_WEEKDAYS.map((weekday) => (
          <div className="booking-calendar__weekday" key={weekday}>
            {weekday}
          </div>
        ))}
        {days.map((day) => {
          if (!day.currentMonth) {
            return (
              <span
                className="booking-calendar__cell is-outside"
                aria-hidden="true"
                key={day.iso}
              />
            );
          }
          const availability = availabilityFor(day.iso);
          const isSelected = day.iso === draft.date;
          const outOfWindow = day.iso < today || day.iso > windowEnd;
          const count = availability.availableStarts.length;
          const state = availability.closed
            ? "is-closed"
            : outOfWindow
              ? "is-past"
              : !countsKnown
                ? "is-unknown"
                : count > 0
                  ? "is-available"
                  : "is-full";
          const label = availability.closed
            ? "휴진"
            : outOfWindow
              ? ""
              : !countsKnown
                ? appointmentsStatus === "loading"
                  ? "확인 중"
                  : ""
                : count > 0
                  ? `가능 ${count}`
                  : "마감";
          return (
            <button
              type="button"
              className={`booking-calendar__cell ${state} ${isSelected ? "is-selected" : ""}`}
              disabled={(availability.closed || outOfWindow) && !isSelected}
              aria-pressed={isSelected}
              aria-label={`${koreanDateLabel(day.iso)} ${label}`}
              title={
                countsKnown
                  ? bookingDayTitle(availability, draft.bucket)
                  : koreanDateLabel(day.iso)
              }
              onClick={() => selectDate(day.iso)}
              key={day.iso}
            >
              <span>{day.day}</span>
              {label && <small>{label}</small>}
              {hasShortenedMorning(availability.policy) &&
                !outOfWindow &&
                draft.bucket === "STANDARD_MORNING" && <em>단축</em>}
            </button>
          );
        })}
      </div>
      {appointmentsStatus === "error" && (
        <p className="booking-calendar__notice" role="alert">
          예약 현황을 불러오지 못해 날짜별 가능 수를 표시하지 않습니다. 날짜를 고르면
          예약 시간에서 Backend가 다시 확인합니다.
        </p>
      )}
      {(selected.closed || (countsKnown && selected.availableStarts.length === 0)) && (
        <p className="booking-calendar__notice" role="status">
          {selected.closed
            ? "선택한 날짜는 휴진일입니다."
            : "선택한 날짜에는 현재 검사 조건으로 예약 가능한 시간이 없습니다."}{" "}
          아래 다음 가능일을 선택해 주세요.
        </p>
      )}
      <div className="booking-calendar__quick">
        <span>다음 가능일</span>
        {!countsKnown ? (
          <span>
            {appointmentsStatus === "loading" ? "예약 현황을 확인하는 중입니다." : "표시할 수 없습니다."}
          </span>
        ) : nextAvailable.length > 0 ? (
          nextAvailable.map((item) => (
            <button type="button" onClick={() => selectDate(item.date)} key={item.date}>
              {shortDateLabel(item.date)} · {item.availableStarts.length}개
            </button>
          ))
        ) : (
          <span>{shortDateLabel(windowEnd)}까지 가능한 날짜가 없습니다.</span>
        )}
      </div>
    </div>
  );
}
