/**
 * The rule that groups the notices by the day they were raised, as the Figma's list does with
 * «Hoy» and «Ayer» (frame 128:13338). The dialog of the background work uses the same days to
 * say when a task finished.
 */

import type { components } from '../../../shared/api/schema.ts';
import { NOTICES } from './texts.ts';

type Notice = components['schemas']['Notice'];

/** The notices of one day, under the day's heading. */
export interface NoticeDay {
  /** «Hoy», «Ayer» or the date, such as «12 de noviembre de 2026». */
  readonly label: string;
  /** The day's notices, in the core's order, newest first. */
  readonly notices: readonly Notice[];
}

const DATE = new Intl.DateTimeFormat('es', { day: 'numeric', month: 'long', year: 'numeric' });

// The local calendar day, so «Hoy» means the person's day, not the day in UTC.
function dayKey(moment: Date): string {
  return `${moment.getFullYear().toString()}-${moment.getMonth().toString()}-${moment.getDate().toString()}`;
}

/** Where a moment falls among the person's calendar days, counted from the present. */
export const CalendarDay = {
  Today: 'today',
  Yesterday: 'yesterday',
  /** Any day before yesterday. */
  Earlier: 'earlier',
} as const;

/** One of the calendar days of a moment. */
export type CalendarDay = (typeof CalendarDay)[keyof typeof CalendarDay];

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

/**
 * Names the day of a moment, measured from the present.
 *
 * @param moment - When the notice was raised.
 * @param now - The present.
 * @returns «Hoy», «Ayer» or the date in words.
 */
export function dayLabel(moment: Date, now: Date): string {
  switch (calendarDayOf(moment, now)) {
    case CalendarDay.Today:
      return NOTICES.today;
    case CalendarDay.Yesterday:
      return NOTICES.yesterday;
    case CalendarDay.Earlier:
      return DATE.format(moment);
  }
}

/**
 * Groups the notices by day, keeping the core's order inside and between the days.
 *
 * A notice without its time joins the day of the notice before it, or «Hoy» when it comes
 * first, so no notice drops out of the list.
 *
 * @param notices - The notices, newest first, as the core lists them.
 * @param now - The present.
 * @returns The days, each with its notices.
 */
export function groupByDay(notices: readonly Notice[], now: Date): readonly NoticeDay[] {
  const days: { label: string; notices: Notice[] }[] = [];
  for (const notice of notices) {
    const last = days.at(-1);
    const label =
      notice.raised_at === null
        ? (last?.label ?? NOTICES.today)
        : dayLabel(new Date(notice.raised_at), now);
    if (last?.label === label) {
      last.notices.push(notice);
    } else {
      days.push({ label, notices: [notice] });
    }
  }
  return days;
}
