/** The reads behind the list of batches and its reminders (UC-06 main.4, V5, V11). */

import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome, type LocalApi } from '../../api/local-api.ts';
import type { components } from '../../../shared/api/schema.ts';
import type { Loaded } from '../../api/loaded.ts';
import { failureText } from './calls.ts';
import type { BatchRow } from './follow-view.ts';
import { readAssignments } from './verdicts.ts';

type Schemas = components['schemas'];

/** What the page «Lotes» shows. */
export interface FollowData {
  readonly rows: readonly BatchRow[];
  readonly surveys: ReadonlyMap<string, string>;
  readonly cameras: ReadonlyMap<string, string>;
  readonly people: ReadonlyMap<string, string>;
  readonly fields: ReadonlyMap<string, string>;
  /** Doubtful fields that wait for a review batch, when they are many or old (UC-06 V5). */
  readonly review: Schemas['ReviewReminder'] | null;
  /** Fields that stopped being Final and wait for a batch (UC-06 V11). */
  readonly reopened: Schemas['ReopenedFieldsReminder'] | null;
  /** Whether a reminder could not be read, which the page says. */
  readonly remindersFailed: boolean;
  /** How many batches the core listed without a summary, which the page says. */
  readonly unread: number;
}

// The list of batches comes first and the summaries follow, since the core lists the figures of
// the waiting batches in one read and their codes in none: get_batch_change_result gives the
// summary of any batch, changed or not. A summary that fails costs only its row, unless all fail.
async function readRows(
  api: LocalApi,
  coordinator: PersonId,
): Promise<Loaded<{ readonly rows: readonly BatchRow[]; readonly unread: number }>> {
  const listed = await api.call('/annotation/list_batches_to_distribute', { coordinator });
  if (listed.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(listed) };
  }
  const [summaries, assignments] = await Promise.all([
    Promise.all(
      listed.answer.map((figures) =>
        api.call('/annotation/get_batch_change_result', { coordinator, batch: figures.batch }),
      ),
    ),
    readAssignments(api, coordinator),
  ]);
  const rows: BatchRow[] = [];
  let unread = 0;
  let failure: string | undefined;
  for (const [index, figures] of listed.answer.entries()) {
    const read = summaries[index];
    if (read === undefined) {
      continue;
    }
    if (read.outcome !== CallOutcome.Done) {
      unread += 1;
      failure = failureText(read);
      continue;
    }
    const summary = read.answer.batches.find((batch) => batch.batch === figures.batch);
    if (summary !== undefined) {
      const theirs = assignments.filter((assignment) => assignment.batch === summary.code);
      rows.push({ figures, summary, assignments: theirs });
    }
  }
  return failure !== undefined && rows.length === 0
    ? { kind: 'failed', message: failure }
    : { kind: 'ready', value: { rows, unread } };
}

/**
 * Reads the batches, the names that the rows show and the two reminders.
 *
 * A read of names that fails leaves the identifiers' first letters in their place, since the
 * list still works without them.
 *
 * @param api - The local API.
 * @param coordinator - The person who uses PACHA.
 * @returns The page's data, or the words of the read of batches that failed.
 */
export async function readFollow(
  api: LocalApi,
  coordinator: PersonId,
): Promise<Loaded<FollowData>> {
  const [rows, surveys, cameras, people, fields, review, reopened] = await Promise.all([
    readRows(api, coordinator),
    api.call('/field_register/list_surveys', { member: coordinator }),
    api.call('/field_register/list_cameras', { member: coordinator, owner: null, state: null }),
    api.call('/synchronisation/get_people_listing', { coordinator, role: null, status: null }),
    api.call('/annotation/list_observation_fields', { member: coordinator }),
    api.call('/annotation/get_review_reminder', { coordinator }),
    api.call('/annotation/get_reopened_fields_reminder', { coordinator }),
  ]);
  if (rows.kind !== 'ready') {
    return rows;
  }
  return {
    kind: 'ready',
    value: {
      rows: rows.value.rows,
      unread: rows.value.unread,
      surveys: new Map(
        surveys.outcome === CallOutcome.Done
          ? surveys.answer.map((item) => [item.survey, item.name])
          : [],
      ),
      cameras: new Map(
        cameras.outcome === CallOutcome.Done
          ? cameras.answer.map((item) => [item.camera, item.identifier])
          : [],
      ),
      people: new Map(
        people.outcome === CallOutcome.Done
          ? people.answer.people.map((item) => [item.person, item.full_name])
          : [],
      ),
      fields: new Map(
        fields.outcome === CallOutcome.Done
          ? fields.answer.map((item) => [item.field, item.name])
          : [],
      ),
      review: review.outcome === CallOutcome.Done ? review.answer : null,
      reopened: reopened.outcome === CallOutcome.Done ? reopened.answer : null,
      remindersFailed: review.outcome !== CallOutcome.Done || reopened.outcome !== CallOutcome.Done,
    },
  };
}
