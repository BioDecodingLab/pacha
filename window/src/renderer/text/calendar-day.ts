/**
 * Where a moment of the past falls among the person's calendar days, counted from the present.
 *
 * The notices of the background work group by «Hoy» and «Ayer», and the synchronisation says
 * «ayer» before a time, so the rule lives here, apart from either screen, and neither screen
 * depends on the other (C14 of D-1066).
 */

/** Where a moment falls among the person's calendar days, counted from the present. */
export const CalendarDay = {
  Today: 'today',
  Yesterday: 'yesterday',
  /** Any day before yesterday. */
  Earlier: 'earlier',
} as const;

/** One of the calendar days of a moment. */
export type CalendarDay = (typeof CalendarDay)[keyof typeof CalendarDay];

// The local calendar day, so «Hoy» means the person's day, not the day in UTC.
function dayKey(moment: Date): string {
  return `${moment.getFullYear().toString()}-${moment.getMonth().toString()}-${moment.getDate().toString()}`;
}

/**
 * Tells on which calendar day a past moment falls, from the present.
 *
 * @param moment - The moment, such as when a notice was raised.
 * @param now - The present.
 * @returns Today, yesterday or earlier.
 */
export function calendarDayOf(moment: Date, now: Date): CalendarDay {
  if (dayKey(moment) === dayKey(now)) {
    return CalendarDay.Today;
  }
  const yesterday = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1);
  return dayKey(moment) === dayKey(yesterday) ? CalendarDay.Yesterday : CalendarDay.Earlier;
}
