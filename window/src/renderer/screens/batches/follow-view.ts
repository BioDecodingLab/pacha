/** The pure rules of the list of batches: what a row says, what she may do, and the filters. */

import type { components } from '../../../shared/api/schema.ts';
import { difficultyOf, type Difficulty } from './partition-view.ts';
import { listWords } from './texts.ts';
import { FOLLOW } from './follow-texts.ts';

type Schemas = components['schemas'];

/** How many rows one page of the list holds. */
export const PAGE_SIZE = 10;

/**
 * One batch of the list: the figures of the waiting batch, the summary that names it and its
 * assignments.
 *
 * No read lists them together, so the screen joins the figures and the summary by the batch's
 * identifier, and the assignments by its code.
 */
export interface BatchRow {
  readonly figures: Schemas['BatchToDistribute'];
  readonly summary: Schemas['BatchSummary'];
  readonly assignments: readonly Schemas['AssignmentRow'][];
}

/** An act on a batch that the row's menu offers (UC-06 V2, V6, V9, V10). */
export type BatchActName = 'change' | 'delete' | 'cancel' | 'discard';

/** An act of the menu, with the reason that greys it out. */
export interface ActChoice {
  readonly act: BatchActName;
  readonly blocked: string | undefined;
}

/**
 * Says whether an assignment is still at work, so that its holder holds the batch.
 *
 * @param assignment - The assignment.
 * @returns Whether it is Issued or Being worked.
 */
export function isWorking({ state }: Schemas['AssignmentRow']): boolean {
  return state === 'Issued' || state === 'Being worked';
}

/**
 * Says whether the reads show an answer in the batch.
 *
 * A sequence complete, a field Final or an assignment with a sequence answered shows one. An
 * answer that waits for its stamp shows in none, and the core then refuses the act.
 *
 * @param summary - The batch.
 * @param assignments - Its assignments.
 * @returns Whether an answer is known.
 */
export function hasKnownAnswers(
  summary: Schemas['BatchSummary'],
  assignments: readonly Schemas['AssignmentRow'][],
): boolean {
  return (
    summary.share_complete > 0 ||
    summary.progress.some((figure) => figure.final > 0) ||
    assignments.some((assignment) => assignment.progress.answered > 0)
  );
}

/**
 * What the assignments say about a late answer (UC-06 V8.1).
 *
 * «recent» is an answer within the days of the notice. «unsure» is an answer in an assignment
 * that is over, whose age the read does not judge, so only the core can tell.
 */
export type LateAnswer = 'recent' | 'unsure' | 'none';

/**
 * Reads from the assignments of a batch whether an answer in it came lately.
 *
 * @param assignments - The assignments of the batch.
 * @returns What they say.
 */
export function lateAnswerOf(assignments: readonly Schemas['AssignmentRow'][]): LateAnswer {
  const answered = assignments.filter((assignment) => assignment.last_answer_on !== null);
  if (answered.some((assignment) => isWorking(assignment) && !assignment.past_notice)) {
    return 'recent';
  }
  return answered.some((assignment) => !isWorking(assignment)) ? 'unsure' : 'none';
}

/**
 * Lists the acts of a batch, in the order of the menu.
 *
 * A complete batch only loses its answers (UC-06 V10). An open batch is changed or deleted only
 * while nobody holds it and nothing answered it (UC-06 V2, V9, D-518), and cancelled at any time
 * (UC-06 V6).
 *
 * @param row - The batch with its assignments.
 * @param people - The names of the people.
 * @returns The acts, each with why it is greyed out, if it is.
 */
export function actsOf(
  { summary, assignments }: Pick<BatchRow, 'summary' | 'assignments'>,
  people: ReadonlyMap<string, string>,
): readonly ActChoice[] {
  if (summary.state === 'Complete') {
    return [{ act: 'discard', blocked: undefined }];
  }
  const names = namesOf(summary.holders, people);
  const answered = hasKnownAnswers(summary, assignments);
  const change =
    summary.holders.length > 0
      ? FOLLOW.blockedByHolder(names)
      : answered
        ? FOLLOW.blockedByAnswers
        : undefined;
  return [
    { act: 'change', blocked: change },
    { act: 'delete', blocked: change },
    { act: 'cancel', blocked: undefined },
  ];
}

/**
 * Names the people who hold a batch.
 *
 * @param holders - Their identifiers.
 * @param people - The names of the people.
 * @returns The names in one phrase, «alguien» for one that the screen cannot name.
 */
export function namesOf(holders: readonly string[], people: ReadonlyMap<string, string>): string {
  return listWords(holders.map((holder) => people.get(holder) ?? FOLLOW.someone));
}

/**
 * Says whether a row needs the coordinator: a silent assignment, a field that stays open
 * with every holder done, or a batch held off the offer.
 *
 * @param row - The row.
 * @returns Whether it does.
 */
export function needsAttention({ figures }: BatchRow): boolean {
  return (
    figures.silent_assignments.length > 0 ||
    figures.open_fields.length > 0 ||
    figures.held_off !== null
  );
}

/** What the filters of the list hold; an empty list filters nothing. */
export interface RowFilters {
  readonly search: string;
  readonly surveys: readonly string[];
  readonly difficulties: readonly Difficulty['name'][];
  readonly holders: readonly string[];
  readonly attention: boolean;
}

/** The filters before she sets any. */
export const NO_ROW_FILTERS: RowFilters = {
  search: '',
  surveys: [],
  difficulties: [],
  holders: [],
  attention: false,
};

/**
 * Keeps the rows that pass every filter.
 *
 * @param rows - The rows.
 * @param filters - The filters she set.
 * @param cameras - The identifiers of the cameras, which the search reads beside the codes.
 * @returns The rows that pass, in their order.
 */
export function filterRows(
  rows: readonly BatchRow[],
  filters: RowFilters,
  cameras: ReadonlyMap<string, string>,
): readonly BatchRow[] {
  const sought = filters.search.trim().toLocaleLowerCase('es');
  const among = <T>(chosen: readonly T[], values: readonly T[]): boolean =>
    chosen.length === 0 || values.some((value) => chosen.includes(value));
  return rows.filter((row) => {
    const { summary } = row;
    const texts = [summary.code, ...summary.cameras.map((camera) => cameras.get(camera) ?? '')];
    return (
      (sought === '' || texts.some((text) => text.toLocaleLowerCase('es').includes(sought))) &&
      among(filters.surveys, [summary.survey]) &&
      among(filters.difficulties, [difficultyOf(summary.difficulty).name]) &&
      among(filters.holders, summary.holders) &&
      (!filters.attention || needsAttention(row))
    );
  });
}

/**
 * Cuts one page of the rows.
 *
 * @param rows - The filtered rows.
 * @param page - The page asked for, from 1.
 * @returns The page that exists nearest to the one asked for, its rows and how many pages exist.
 */
export function pageOf<T>(
  rows: readonly T[],
  page: number,
): { readonly page: number; readonly pages: number; readonly rows: readonly T[] } {
  const pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  const shown = Math.min(Math.max(page, 1), pages);
  return { page: shown, pages, rows: rows.slice((shown - 1) * PAGE_SIZE, shown * PAGE_SIZE) };
}

/**
 * Words the first and last day of a batch, such as «1–31 may 2025».
 *
 * @param period - The two days, as ISO dates.
 * @returns The words, with the month or the year once when both days share it.
 */
export function dayRange({ start, end }: { readonly start: string; readonly end: string }): string {
  const part = (
    day: string,
  ): { readonly day: string; readonly month: string; readonly year: string } => ({
    day: String(Number(day.slice(8, 10))),
    month: FOLLOW.months[Number(day.slice(5, 7)) - 1] ?? '',
    year: day.slice(0, 4),
  });
  const from = part(start);
  const to = part(end);
  if (from.year !== to.year) {
    return `${from.day} ${from.month} ${from.year} – ${to.day} ${to.month} ${to.year}`;
  }
  if (from.month !== to.month) {
    return `${from.day} ${from.month} – ${to.day} ${to.month} ${to.year}`;
  }
  const days = start === end ? from.day : `${from.day}–${to.day}`;
  return `${days} ${from.month} ${from.year}`;
}

/**
 * Counts the whole days of an ISO 8601 duration.
 *
 * The core writes a wait of a year or more in years of 365 days, such as «P1Y35D».
 *
 * @param duration - The duration, such as «P4DT2H».
 * @returns The days, 0 when the duration holds none.
 */
export function daysOf(duration: string): number {
  const [, years, days] = /^P(?:(\d+)Y)?(?:(\d+)D)?/.exec(duration) ?? [];
  return Number(years ?? 0) * 365 + Number(days ?? 0);
}

/**
 * Says whether a duration is longer than a number of days, by one second or more.
 *
 * @param duration - The duration, such as «P3DT5H».
 * @param days - The days to pass.
 * @returns Whether it passes them.
 */
export function exceedsDays(duration: string, days: number): boolean {
  const whole = daysOf(duration);
  return whole > days || (whole === days && /T.*[1-9]/.test(duration));
}

/**
 * Splits the sequences of a batch into two parts of the camera's order (UC-06 V9).
 *
 * @param sequences - The sequences in their order, two or more.
 * @returns The two parts, the first one the larger when the count is odd.
 */
export function halves(sequences: readonly string[]): readonly (readonly string[])[] {
  const cut = Math.ceil(sequences.length / 2);
  return [sequences.slice(0, cut), sequences.slice(cut)];
}

/**
 * Lists the batches that a batch may merge with or move sequences to.
 *
 * Both need the same kind, the same fields and the same blindness, and nobody holding or
 * answering either one (UC-06 V1.1, V9, D-513). No read says whether a batch is blind, so a
 * batch without proposals stands for a blind one, and the core refuses a mix that this misses.
 *
 * @param rows - The open batches.
 * @param source - The batch she changes.
 * @returns The candidates.
 */
export function partnersOf(
  rows: readonly BatchRow[],
  source: Schemas['BatchSummary'],
): readonly Schemas['BatchSummary'][] {
  const fields = (summary: Schemas['BatchSummary']): string => [...summary.fields].sort().join(' ');
  return rows
    .filter(
      ({ summary: other, assignments }) =>
        other.batch !== source.batch &&
        other.state === 'Open' &&
        other.holders.length === 0 &&
        !hasKnownAnswers(other, assignments) &&
        other.kind === source.kind &&
        other.carries_proposals === source.carries_proposals &&
        fields(other) === fields(source),
    )
    .map((row) => row.summary);
}
