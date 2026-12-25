/** The reads behind «Seguimiento del trabajo» (UC-42 main.1, E2). */

import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome, type LocalApi } from '../../api/local-api.ts';
import type { Loaded } from '../../api/loaded.ts';
import type { SignedInPerson } from '../../api/sign-in.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { type Person, readPeople } from '../assign-batches/reads.ts';
import { failureText } from '../batches/calls.ts';
import { BANNERS, REPORT } from './texts.ts';
import {
  EVERY_ASSIGNMENT,
  filterOf,
  isFiltered,
  localDay,
  type ReportQuery,
  shortDay,
} from './view.ts';

type Schemas = components['schemas'];

/** What the report shows. */
export interface Report {
  /** The assignments that match, in the order of the report. */
  readonly rows: readonly Schemas['AssignmentRow'][];
  /** Every assignment, for the menus and the band, whatever she asked. */
  readonly every: readonly Schemas['AssignmentRow'][];
  /** The histories of the batches, none when read by person. */
  readonly histories: readonly Schemas['BatchHistory'][];
  readonly people: ReadonlyMap<string, Person>;
}

/**
 * Reads the assignments that match what she asked, with the histories of their batches.
 *
 * @param api - The local API.
 * @param coordinator - The person who uses PACHA.
 * @param query - What she asked.
 * @returns The report, or the words of the read that failed.
 */
export async function readReport(
  api: LocalApi,
  coordinator: PersonId,
  query: ReportQuery,
): Promise<Loaded<Report>> {
  const filter = filterOf(query);
  const [rows, histories, every, people] = await Promise.all([
    api.call('/annotation/list_assignments', { coordinator, filter }),
    query.readBy === 'Batch'
      ? api.call('/annotation/list_batch_histories', { coordinator, filter })
      : null,
    isFiltered(query)
      ? api.call('/annotation/list_assignments', {
          coordinator,
          filter: filterOf(EVERY_ASSIGNMENT),
        })
      : null,
    readPeople(api, coordinator),
  ]);
  if (rows.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(rows) };
  }
  // A report without its history would hide hand-backs, which main.2 lists.
  if (histories !== null && histories.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(histories) };
  }
  if (every !== null && every.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(every) };
  }
  return {
    kind: 'ready',
    value: {
      rows: rows.answer,
      every: every === null ? rows.answer : every.answer,
      histories: histories === null ? [] : histories.answer,
      people,
    },
  };
}

// The words of the moment of the last exchange: its hour today, its day and hour before.
function momentWords(iso: string, now: Date): string {
  const at = new Date(iso);
  const hour = at.toLocaleTimeString('es', {
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  });
  return at.toDateString() === now.toDateString()
    ? BANNERS.atHour(hour)
    : // The day comes from the same clock as the hour: the text of the moment is in UTC.
      BANNERS.onDay(shortDay(localDay(at), now), hour);
}

/**
 * Reads whether the computer works offline and words when it last synchronised (UC-42 E2).
 *
 * A read that fails leaves no warning, since the report itself is what she asked for.
 *
 * @param api - The local API.
 * @param person - The person and the computer she uses.
 * @param now - The computer's time, which only words the moment.
 * @returns The warning, or null while the computer is up to date.
 */
export async function readOfflineWarning(
  api: LocalApi,
  person: SignedInPerson,
  now: Date,
): Promise<Loaded<string | null>> {
  const [state, last] = await Promise.all([
    api.call('/synchronisation/get_last_synchronisation', { member: person.person }),
    api.call('/synchronisation/get_last_synchronisation_time', {
      this_computer: person.thisComputer,
    }),
  ]);
  // A computer that never exchanged records has no state: the core answers 404 for it.
  if (state.outcome === CallOutcome.Refused && state.refusal.status === 404) {
    return { kind: 'ready', value: BANNERS.neverSynchronised };
  }
  if (state.outcome !== CallOutcome.Done || !state.answer.figures_may_be_out_of_date) {
    return { kind: 'ready', value: null };
  }
  const at =
    (last.outcome === CallOutcome.Done ? last.answer : null) ?? state.answer.last_synchronised_at;
  return { kind: 'ready', value: BANNERS.offline(momentWords(at, now)) };
}

/**
 * Reads the batch that an act of the report touches, which the dialogs of UC-07 need.
 *
 * @param api - The local API.
 * @param coordinator - The person who uses PACHA.
 * @param batch - The batch's identifier.
 * @returns The batch, or the words of what went wrong.
 */
export async function readActedBatch(
  api: LocalApi,
  coordinator: PersonId,
  batch: string,
): Promise<Loaded<Schemas['BatchSummary']>> {
  const read = await api.call('/annotation/get_batch_change_result', { coordinator, batch });
  if (read.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(read) };
  }
  const found = read.answer.batches.find((each) => each.batch === batch);
  return found === undefined
    ? { kind: 'failed', message: REPORT.batchGone }
    : { kind: 'ready', value: found };
}
