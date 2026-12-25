/**
 * The rule that groups the notices by the day they were raised, as the Figma's list does with
 * «Hoy» and «Ayer» (frame 128:13338). The dialog of the background work uses the same days to
 * say when a task finished; the rule of the days is in `text/calendar-day.ts`.
 */

import type { components } from '../../../shared/api/schema.ts';
import { CalendarDay, calendarDayOf } from '../../text/calendar-day.ts';
import { escalationNotice } from '../escalation/escalation-view.ts';
import { NOTICES, storeFindingText, type StoreFinding } from './texts.ts';

type Notice = components['schemas']['Notice'];

// The kinds under which the check of the cloud store lists its notices (UC-10 E20, E24). Two of
// them serve other notices too, whose text is no JSON, so a text that does not read as a finding
// keeps its words (SC19 of the Media design).
const STORE_FINDING_KINDS: ReadonlySet<string> = new Set([
  'MediumMissingOrAltered',
  'UnimportedFile',
  'CopyRemoved',
]);

/** The notices of one day, under the day's heading. */
export interface NoticeDay {
  /** «Hoy», «Ayer» or the date, such as «12 de noviembre de 2026». */
  readonly label: string;
  /** The day's notices, in the core's order, newest first. */
  readonly notices: readonly Notice[];
}

const DATE = new Intl.DateTimeFormat('es', { day: 'numeric', month: 'long', year: 'numeric' });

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

function textOf(keys: Readonly<Record<string, unknown>>, key: string): string | null {
  const value = keys[key];
  return typeof value === 'string' ? value : null;
}

/**
 * Reads the keys of a notice whose text is a JSON object.
 *
 * @param text - The notice's text.
 * @returns The object's keys, or null when the text is no JSON object.
 */
export function readKeys(text: string | null): Readonly<Record<string, unknown>> | null {
  if (text === null) {
    return null;
  }
  let parsed: unknown;
  try {
    parsed = JSON.parse(text);
  } catch {
    return null;
  }
  if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) {
    return null;
  }
  return parsed as Readonly<Record<string, unknown>>;
}

/**
 * Reads the text of a notice of the check of the cloud store.
 *
 * @param text - The notice's text.
 * @returns The finding's keys, or null when the text is no finding of the check.
 */
export function readStoreFinding(text: string | null): StoreFinding | null {
  const keys = readKeys(text);
  if (keys === null) {
    return null;
  }
  const problem = textOf(keys, 'problem');
  const folder = textOf(keys, 'folder');
  const name = textOf(keys, 'name');
  if (problem === null || folder === null || name === null) {
    return null;
  }
  return { problem, folder, name, file: textOf(keys, 'file'), card: textOf(keys, 'card') };
}

/**
 * Gives the words that a notice's row shows.
 *
 * A notice of the check of the cloud store is worded in Spanish from its keys. A notice that an
 * escalation raises is worded by `escalationNotice`. Any other notice shows the text the core
 * gave it, and a notice without text shows «Aviso de PACHA».
 *
 * @param notice - The notice.
 * @returns The title of its row.
 */
export function noticeTitle(notice: Notice): string {
  if (STORE_FINDING_KINDS.has(notice.kind)) {
    const finding = readStoreFinding(notice.text);
    const words = finding === null ? null : storeFindingText(finding);
    if (words !== null) {
      return words;
    }
  }
  return escalationNotice(notice) ?? notice.text ?? NOTICES.untitled;
}
