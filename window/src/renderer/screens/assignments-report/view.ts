/**
 * The pure rules of the report: the filter it sends, the lines of the table and their words
 * (UC-42).
 */

import type { components } from '../../../shared/api/schema.ts';
import { PEOPLE } from '../assign-batches/texts.ts';
import { FOLLOW } from '../batches/follow-texts.ts';
import type { Act } from '../assign-batches/PersonActDialog.tsx';
import { HAND_BACK_REASONS, HISTORY, PROGRESS_UNITS, ROW } from './texts.ts';

type Schemas = components['schemas'];

/** What the coordinator asks of the report; null keeps every value (UC-42 main.1). */
export interface ReportQuery {
  readonly readBy: Schemas['ReadBy'];
  readonly batch: string | null;
  readonly person: string | null;
  readonly state: Schemas['AssignmentState'] | null;
  /** A month such as «2025-09», whose days the period covers. */
  readonly month: string | null;
}

/** The report at its start: every assignment, read by batch. */
export const EVERY_ASSIGNMENT: ReportQuery = {
  readBy: 'Batch',
  batch: null,
  person: null,
  state: null,
  month: null,
};

const two = (value: number): string => String(value).padStart(2, '0');

/**
 * Gives the first and last day of a month.
 *
 * @param month - The month, such as «2025-09».
 * @returns The period of its days.
 */
export function periodOf(month: string): Schemas['Period'] {
  const [year = 0, number = 1] = month.split('-').map(Number);
  // Day zero of the next month is the last day of this one.
  const last = new Date(Date.UTC(year, number, 0)).getUTCDate();
  return { start: `${month}-01`, end: `${month}-${two(last)}` };
}

/**
 * Builds the filter that both reads of the report send.
 *
 * @param query - What she asked.
 * @returns The filter of the core.
 */
export function filterOf(query: ReportQuery): Schemas['AssignmentFilter'] {
  return {
    read_by: query.readBy,
    batch: query.batch,
    person: query.person,
    state: query.state,
    period: query.month === null ? null : periodOf(query.month),
  };
}

/**
 * Tells whether the query leaves assignments out.
 *
 * @param query - What she asked.
 * @returns True when a filter is set.
 */
export function isFiltered(query: ReportQuery): boolean {
  return (
    query.batch !== null || query.person !== null || query.state !== null || query.month !== null
  );
}

/**
 * Lists the months that the period menu offers, the current one first, back to the oldest
 * assignment: no assignment reached a state before PACHA issued it (UC-42 main.1).
 *
 * @param today - The day of the computer, which only words the choices and decides nothing.
 * @param since - The ISO day of the oldest issue, or undefined when nothing was issued.
 * @returns Each month with its name; a month of another year says its year.
 */
export function monthChoices(
  today: Date,
  since: string | undefined,
): { readonly value: string; readonly label: string }[] {
  const names = new Intl.DateTimeFormat('es', { month: 'long', timeZone: 'UTC' });
  const [year = today.getFullYear(), month = today.getMonth() + 1] = (since ?? '')
    .split('-')
    .filter((part) => part !== '')
    .map(Number);
  // A computer whose clock runs behind still offers the current month.
  const count = Math.max(1, (today.getFullYear() - year) * 12 + today.getMonth() + 2 - month);
  return Array.from({ length: count }, (_, back) => {
    const first = new Date(Date.UTC(today.getFullYear(), today.getMonth() - back, 1));
    const year = first.getUTCFullYear();
    const name = names.format(first);
    return {
      value: `${String(year)}-${two(first.getUTCMonth() + 1)}`,
      label: year === today.getFullYear() ? name : `${name} de ${String(year)}`,
    };
  });
}

/**
 * Gives the day a silence started: the last answer, or the issue when there is none (D-519).
 *
 * @param row - The assignment.
 * @returns The ISO day.
 */
export function silentSince(row: Schemas['AssignmentRow']): string {
  return row.last_answer_on ?? row.issued_on;
}

/**
 * Picks the assignment that has been silent the longest, which the band names (UC-07 V6).
 *
 * @param rows - Every assignment.
 * @returns The past-notice assignment that fell silent first, or undefined.
 */
export function longestSilent(
  rows: readonly Schemas['AssignmentRow'][],
): Schemas['AssignmentRow'] | undefined {
  return rows
    .filter((row) => row.past_notice)
    .sort((first, second) => silentSince(first).localeCompare(silentSince(second)))[0];
}

/**
 * Tells whether the search text is in the person's name or the batch's code.
 *
 * @param row - The assignment.
 * @param search - What she typed.
 * @returns True when the row stays.
 */
export function matchesSearch(row: Schemas['AssignmentRow'], search: string): boolean {
  const wanted = search.trim().toLocaleLowerCase('es');
  return [row.person, row.batch].some((text) => text.toLocaleLowerCase('es').includes(wanted));
}

const DURATION = /^P(?:(\d+)Y)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?)?$/u;

/** What the cell of a specialist's time limit reads. */
export interface TimeLeft {
  readonly words: string;
  /** The second line, or null once the limit ran out, since it would end no sentence. */
  readonly note: string | null;
}

/**
 * Words the time left of a specialist's limit, a part of a day counting as a day (D-270).
 *
 * @param duration - The ISO 8601 duration of the core, such as «P3DT12H».
 * @returns «le quedan 4 días» with its second line, or that the limit ran out.
 */
export function timeLeft(duration: string): TimeLeft {
  const [, years, days, hours, minutes, seconds] = DURATION.exec(duration) ?? [];
  const number = (text: string | undefined): number => Number(text ?? 0);
  const total =
    number(years) * 365 +
    number(days) +
    (number(hours) * 3600 + number(minutes) * 60 + number(seconds)) / 86400;
  return total > 0
    ? { words: ROW.timeLeft(Math.ceil(total)), note: ROW.timeLimit }
    : { words: ROW.timeOver, note: null };
}

/**
 * Words the progress of an assignment in the unit of its kind (UC-42 main.2).
 *
 * @param kind - The kind of the assignment.
 * @param progress - The answered and the total.
 * @returns Such as «5 de 24 dudas».
 */
export function progressWords(
  kind: Schemas['AssignmentKind'],
  progress: Schemas['AssignmentProgress'],
): string {
  const [one, many] = PROGRESS_UNITS[kind];
  const unit = progress.total === 1 ? one : many;
  return `${String(progress.answered)} de ${String(progress.total)} ${unit}`;
}

/**
 * Words a day as the frame does, with the year only when it is not this year's.
 *
 * @param iso - An ISO day, or a moment that starts with one.
 * @param today - The computer's day, which only words dates.
 * @returns Such as «3 oct», or «3 oct 2024».
 */
export function shortDay(iso: string, today: Date): string {
  const [year = '', month = '', day = ''] = iso.slice(0, 10).split('-');
  const words = `${String(Number(day))} ${FOLLOW.months[Number(month) - 1] ?? ''}`;
  return Number(year) === today.getFullYear() ? words : `${words} ${year}`;
}

/**
 * Gives the day of a moment on this computer's clock.
 *
 * @param moment - Any moment.
 * @returns The ISO day, such as «2025-10-03».
 */
export function localDay(moment: Date): string {
  return `${String(moment.getFullYear())}-${two(moment.getMonth() + 1)}-${two(moment.getDate())}`;
}

/**
 * Words a day, naming today «hoy».
 *
 * @param iso - An ISO day.
 * @param today - The computer's day.
 * @returns Such as «6 oct».
 */
export function reportDay(iso: string, today: Date): string {
  return iso === localDay(today) ? ROW.today : shortDay(iso, today);
}

/** One line of a batch's history, under its rows. */
export interface HistoryLine {
  readonly key: string;
  readonly text: string;
}

/**
 * Words the history of one batch: hand-backs, replaced people and escalations (UC-42 main.2).
 *
 * @param history - What the core keeps of the batch.
 * @param who - Names a person, with her role when the window knows it.
 * @param today - The computer's day, which only words dates.
 * @returns One line each.
 */
export function historyLines(
  history: Schemas['BatchHistory'],
  who: (name: string) => string,
  today: Date,
): HistoryLine[] {
  return [
    ...history.hand_backs.map((each) =>
      HISTORY.handedBack(
        who(each.person),
        shortDay(each.handed_back_on, today),
        HAND_BACK_REASONS[each.reason],
        each.note,
      ),
    ),
    ...history.people_replaced.map((name) => HISTORY.replaced(who(name))),
    ...history.escalations.map((each) =>
      HISTORY.escalated(
        each.assigned_by,
        each.holder,
        shortDay(each.escalated_on, today),
        each.progress.answered,
        each.progress.total,
      ),
    ),
  ].map((text, index) => ({ key: `${history.batch} ${String(index)}`, text }));
}

/** One line of the table: an assignment, or a batch that only has history. */
export type ReportLine =
  | {
      readonly kind: 'assignment';
      readonly key: string;
      readonly row: Schemas['AssignmentRow'];
      readonly history: readonly HistoryLine[];
    }
  | {
      readonly kind: 'history';
      readonly key: string;
      readonly code: string;
      readonly history: readonly HistoryLine[];
    };

/**
 * Builds the lines of the table. Read by batch, each batch's history follows its last row, and a
 * batch with history and no row of its own closes the list, because the history lists every
 * hand-back whatever period she asked for (UC-42 main.2). No row at all gives no line, so the
 * list reads as empty (E1).
 *
 * @param rows - The assignments that match, in the report's order.
 * @param histories - The histories of the batches, none when read by person.
 * @param who - Names a person of a history.
 * @param today - The computer's day, which only words dates.
 * @returns The lines.
 */
export function reportLines(
  rows: readonly Schemas['AssignmentRow'][],
  histories: readonly Schemas['BatchHistory'][],
  who: (name: string) => string,
  today: Date,
): ReportLine[] {
  if (rows.length === 0) {
    return [];
  }
  const byCode = new Map(histories.map((each) => [each.batch, historyLines(each, who, today)]));
  const lines: ReportLine[] = rows.map((row, index) => {
    const last = rows.findLastIndex((other) => other.batch === row.batch) === index;
    return {
      kind: 'assignment',
      key: row.assignment,
      row,
      history: last ? (byCode.get(row.batch) ?? []) : [],
    };
  });
  const shown = new Set(rows.map((row) => row.batch));
  for (const [code, history] of byCode) {
    if (!shown.has(code) && history.length > 0) {
      lines.push({
        kind: 'history',
        key: `history ${code}`,
        code,
        history: history.map((line) => ({ ...line, text: HISTORY.onBatch(code, line.text) })),
      });
    }
  }
  return lines;
}

/**
 * Words what the screen says once PACHA saved an act: a discard leaves the assignment Complete,
 * so its sentence differs (UC-07 V5).
 *
 * @param act - The act that she confirmed.
 * @returns The sentence.
 */
export function noticeAfter(act: Act): string {
  return act === 'discard' ? PEOPLE.discardRecorded : PEOPLE.recorded;
}
